/* brain.b1 integer decoder. No network, dynamic code, model downloads or dependencies.
   Browser: globalThis.BrainV3. Node: require('./decoder.js'). See README.md. */
(function (root) {
  'use strict';
  const DIM = 128, LIMIT = 256, WIDTH = 32;
  const FILES = Object.freeze(['manifest.json', 'weights.bin', 'scales.bin', 'tables.bin']);
  const MAX = [32768, 4563584, 68992, 1536];
  const TABLE_HASH = 'f9e1d54a2ee1ae8c0ecac0262e18cd5bc3be63e8388ea8f748538d8d1b8a5db5';

  function check(condition, message) {
    if (!condition) throw new Error(message);
  }
  async function sha256(bytes) {
    check(root.crypto?.subtle, 'Web Crypto unavailable. Use a secure browser context.');
    const raw = await root.crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(raw), x => x.toString(16).padStart(2, '0')).join('');
  }
  function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
  function exactKeys(object, keys) {
    check(object && same(Object.keys(object).sort(), [...keys].sort()), 'Unexpected field set');
  }
  function canonical(x) {
    if (Array.isArray(x)) return x.map(canonical);
    if (x && typeof x === 'object')
      return Object.fromEntries(Object.keys(x).sort().map(key => [key, canonical(x[key])]));
    return x;
  }

  function schema(m) {
    exactKeys(m, ['act', 'config', 'files', 'format', 'logitExponent', 'tensors']);
    check(m.format === 'brain.b1' && m.logitExponent === -10 &&
      ['PKM-T', 'D-S'].includes(m.config), 'Unsupported export format');
    exactKeys(m.files, FILES.slice(1));
    const layers = m.config === 'D-S' ? 4 : 2;
    const shapes = {'position.weight': [256, 128], 'token.weight': [128, 128]};
    const scales = ['embed'], norms = [];
    function norm(path, input) {
      scales.push(path);
      shapes[path + '.weight'] = [128];
      norms.push(['eps:' + path, input]);
    }
    function matrix(path, rows, cols) {
      scales.push(path);
      shapes[path + '.weight'] = [rows, cols];
      return path;
    }
    let ex = 'embed';
    for (let i = 0; i < layers; i++) {
      const base = 'blocks.' + i + '.';
      norm(base + 'n1', ex);
      matrix(base + 'attn.qkv', 384, 128);
      ex = matrix(base + 'attn.out', 128, 128);
      norm(base + 'n2', ex);
      if (layers === 2 && i === 1) {
        matrix(base + 'ff.query', 128, 128);
        scales.push(base + 'ff.subkeys');
        shapes[base + 'ff.subkeys'] = [2, 256, 64];
        matrix(base + 'ff.values', 65536, 64);
        ex = matrix(base + 'ff.project', 128, 64);
      } else {
        matrix(base + 'ff.up', 512, 128);
        scales.push(base + 'ff.square');
        ex = matrix(base + 'ff.down', 128, 512);
      }
    }
    norm('norm', ex);
    exactKeys(m.act, scales.concat(norms.map(([k]) => k)));
    for (const k of scales) {
      const c = m.act[k];
      check(Number.isInteger(c) && c >= -16 && c <= 2, 'Unsafe activation exponent');
    }
    for (const [k, parent] of norms) {
      const expected = Math.floor(256e-5 * 2 ** (-2 * m.act[parent]) + 0.5);
      check(m.act[k] === expected, 'Unexpected RMS epsilon');
    }
    return {shapes, layers};
  }

  async function load(input, expectedManifestSha256) {
    check(typeof expectedManifestSha256 === 'string' && /^[a-fA-F0-9]{64}$/.test(expectedManifestSha256),
      'A trusted SHA-256 for manifest.json is required');
    const pin = expectedManifestSha256.toLowerCase();
    exactKeys(input, FILES);
    // Take private copies before yielding so later mutations cannot affect inference.
    const files = Object.create(null);
    FILES.forEach((name, i) => {
      const f = input[name];
      check(f instanceof Uint8Array && f.length > 0 && f.length <= MAX[i],
        'Missing or oversized ' + name);
      files[name] = new Uint8Array(f);
    });
    check(await sha256(files['manifest.json']) === pin, 'SHA-256 mismatch: manifest.json');
    const raw = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(files['manifest.json']);
    const m = JSON.parse(raw);
    check(JSON.stringify(canonical(m)) + '\n' === raw, 'Noncanonical manifest');
    const {shapes, layers} = schema(m);
    for (const name of FILES.slice(1)) {
      const f = files[name], info = m.files[name];
      exactKeys(info, ['bytes', 'sha256']);
      check(info.bytes === f.length, 'Length mismatch: ' + name);
      check(await sha256(f) === info.sha256, 'SHA-256 mismatch: ' + name);
    }
    check(m.files['tables.bin'].sha256 === TABLE_HASH, 'Unexpected lookup tables');
    const weights = new Int8Array(files['weights.bin'].buffer);
    const exponents = new Int8Array(files['scales.bin'].buffer);
    check(!weights.includes(-128) && !exponents.some(k => k < -16 || k > 4), 'Out-of-range tensor');
    const names = Object.keys(shapes).sort(), tensors = Object.create(null);
    check(Array.isArray(m.tensors) && names.length === m.tensors.length, 'Missing or extra tensor');
    let wo = 0, eo = 0;
    for (let i = 0; i < names.length; i++) {
      const t = m.tensors[i], name = names[i], shape = shapes[name];
      exactKeys(t, ['name','shape','exponentShape','offset','exponentOffset']);
      const eShape = shape.length === 1 ? shape : shape.slice(0, -1);
      check(t.name === name && same(shape,t.shape) && same(eShape,t.exponentShape) &&
        t.offset === wo && t.exponentOffset === eo, 'Tensor layout mismatch: ' + name);
      const n = shape.reduce((a,b) => a*b), k = eShape.reduce((a,b) => a*b);
      tensors[name] = {w:weights.subarray(wo, wo+n), e:exponents.subarray(eo, eo+k),
        cols:shape[shape.length-1]};
      wo += n;
      eo += k;
    }
    check(wo === weights.length && eo === exponents.length, 'Noncanonical payload size');
    check(Math.max(...tensors['token.weight'].e) + m.act.norm <= 0, 'Unsafe readout exponent');
    const table = new DataView(files['tables.bin'].buffer);
    const exp2 = Int32Array.from({length:256}, (_,i) => table.getInt16(2*i,true));
    const rsqrt = Int32Array.from({length:256}, (_,i) => table.getInt32(512+4*i,true));
    return decoder(m.config, pin, layers, m.act, tensors, exp2, rsqrt);
  }

  // All scaled products outside the RMS Newton step are strictly below 2^53.
  // Never apply Javascript's 32-bit left shift to an unbounded product.
  const powers = Array.from({length:81}, (_,i) => 2 ** (i - 40));
  function shift(x, k) { return Math.floor(x * powers[k+40] + 0.5); }
  function clip(x) { return x < -127 ? -127 : x > 127 ? 127 : x; }
  function top16(scores) {
    const ids = new Int32Array(16);
    for (let i = 0; i < scores.length; i++) {
      let j = Math.min(i, 16);
      while (j > 0 && scores[ids[j-1]] < scores[i]) {
        if (j < 16) ids[j] = ids[j-1];
        j--;
      }
      if (j < 16) ids[j] = i;
    }
    return ids;
  }
  function promptBytes(prompt) {
    if (typeof prompt === 'string') {
      check(/^[\x00-\x7f]{1,256}$/.test(prompt), 'Enter 1 to 256 ASCII bytes');
      return Uint8Array.from(prompt, c => c.charCodeAt(0));
    }
    check(prompt instanceof Uint8Array && prompt.length >= 1 && prompt.length <= LIMIT &&
      !prompt.some(x => x > 127), 'Expected 1 to 256 ASCII bytes');
    return new Uint8Array(prompt);
  }

  function decoder(config, manifestSha256, layers, act, tensors, exp2, rsqrt) {
    function linear(path, x, src, residual, residualExp) {
      const readout = path === 'token';
      const dst = readout ? -10 : act[path];
      const {e,w,cols} = tensors[path + '.weight'];
      const y = new Int32Array(e.length);
      for (let i = 0, base = 0; i < y.length; i++, base += cols) {
        let v = 0;
        for (let j = 0; j < cols; j++) v += x[j] * w[base+j];
        v = shift(v, e[i] + src - dst);
        if (residual) v += shift(residual[i], residualExp - dst);
        y[i] = readout ? v : clip(v);
      }
      return y;
    }
    function norm(path,x) {
      let z = act['eps:' + path];
      for (let i = 0; i < DIM; i++) z += 2 * x[i] * x[i];
      z = Math.max(1,z);
      let s = 0;
      for (let p = 4; z >= p; p *= 4) s++;
      const a = Math.floor(z * powers[54-2*s]);
      const u = BigInt(rsqrt[Math.floor((a-16384)/192)]);
      const v = Number((u * ((3n << 42n) - BigInt(a)*u*u) + (1n << 42n)) >> 43n);
      const {e,w} = tensors[path + '.weight'], y = new Int32Array(DIM);
      for (let j = 0; j < DIM; j++)
        y[j] = clip(shift(x[j]*v*w[j], e[j] - 10 - s - act[path]));
      return y;
    }
    function probabilities(scores, power, factor=1) {
      let best = -2147483648, den = 0;
      for (let i = 0; i < scores.length; i++) best = Math.max(best,scores[i]);
      for (let i = 0; i < scores.length; i++) {
        const k = shift((best - scores[i])*factor, power);
        scores[i] = exp2[Math.min(255,k)];
        den += scores[i];
      }
      for (let i = 0; i < scores.length; i++)
        scores[i] = Math.floor((scores[i]*512 + Math.floor(den/2)) / den);
    }
    function attention(path,x,src,cache,pos) {
      const qkv = linear(path + '.qkv',x,src);
      cache.k.set(qkv.subarray(DIM,2*DIM), pos*DIM);
      cache.v.set(qkv.subarray(2*DIM), pos*DIM);
      const out = new Int32Array(DIM), prob = new Int32Array(pos+1);
      for (let h = 0; h < DIM; h += WIDTH) {
        for (let j = 0; j <= pos; j++) {
          const base = j*DIM + h;
          let dot = 0;
          for (let i = 0; i < WIDTH; i++) dot += qkv[h+i]*cache.k[base+i];
          prob[j] = dot;
        }
        probabilities(prob, 2*act[path+'.qkv']+2);
        for (let i = h; i < h+WIDTH; i++) {
          let sum = 0;
          for (let j = 0; j <= pos; j++) sum += prob[j] * cache.v[j*DIM+i];
          out[i] = clip((sum+256)>>9);
        }
      }
      return out;
    }
    function memory(path,x,src) {
      const q = linear(path+'.query',x,src);
      const keys = tensors[path+'.subkeys'], ek = act[path+'.subkeys'];
      const vals = tensors[path+'.values.weight'], ev = act[path+'.values'];
      const parts = [];
      for (let bank = 0; bank < 2; bank++) {
        const scores = new Int32Array(256);
        for (let j = 0; j < 256; j++) {
          const row = bank*256+j, k = keys.e[row] - ek;
          let sum = 0;
          for (let i = 0; i < 64; i++)
            sum += q[bank*64+i] * clip(shift(keys.w[row*64+i],k));
          scores[j] = sum;
        }
        parts.push({scores,ids:top16(scores)});
      }
      const [a,b] = parts, joint = new Int32Array(256);
      for (let i = 0; i < 256; i++)
        joint[i] = a.scores[a.ids[i>>4]] + b.scores[b.ids[i&15]];
      const pair = top16(joint);
      const prob = Int32Array.from(pair, j => joint[j]);
      probabilities(prob, act[path+'.query'] + ek, 23);
      const out = new Int32Array(64);
      for (let j = 0; j < 16; j++) {
        const slot = 256*a.ids[pair[j]>>4] + b.ids[pair[j]&15];
        const k = vals.e[slot] - ev;
        for (let i = 0; i < 64; i++)
          out[i] += prob[j]*clip(shift(vals.w[slot*64+i],k));
      }
      for (let i = 0; i < 64; i++) out[i] = clip((out[i]+256)>>9);
      return out;
    }
    function forward(id,pos,cache,readout) {
      let ex = act.embed, x = new Int32Array(DIM);
      const token = tensors['token.weight'], position = tensors['position.weight'];
      for (let i = 0; i < DIM; i++)
        x[i] = clip(shift(token.w[id*DIM+i],token.e[id]-ex) +
                    shift(position.w[pos*DIM+i],position.e[pos]-ex));
      for (let i = 0; i < layers; i++) {
        const path = 'blocks.'+i, att = path+'.attn', ff = path+'.ff';
        const n1 = path+'.n1', n2 = path+'.n2';
        let y = attention(att,norm(n1,x),act[n1],cache[i],pos);
        x = linear(att+'.out',y,act[att+'.qkv'],x,ex);
        ex = act[att+'.out'];
        y = norm(n2,x);
        let mix, out, mid;
        if (i === 1 && layers === 2) {
          mix = memory(ff,y,act[n2]);
          out = ff+'.project';
          mid = act[ff+'.values'];
        } else {
          mix = linear(ff+'.up',y,act[n2]);
          out = ff+'.down';
          mid = act[ff+'.square'];
          const k = 2*act[ff+'.up'] - mid;
          for (let j = 0; j < mix.length; j++)
            mix[j] = mix[j] > 0 ? clip(shift(mix[j]*mix[j],k)) : 0;
        }
        x = linear(out,mix,mid,x,ex);
        ex = act[out];
      }
      if (readout) return linear('token',norm('norm',x),act.norm);
    }

    function* iterate(prompt, steps, logitsOnly) {
      const ids = promptBytes(prompt);
      check(Number.isInteger(steps) && steps >= 1 && steps <= LIMIT, 'Expected 1 to 256 steps');
      const tokens = new Uint8Array(ids.length+steps);
      tokens.set(ids);
      const cache = Array.from({length:layers}, () =>
        ({k:new Int8Array(DIM*LIMIT),v:new Int8Array(DIM*LIMIT)}));
      for (let end = ids.length; end < tokens.length; end++) {
        let logits;
        // A rolling window changes every learned position. Rebuild all rows.
        if (end === ids.length || end > LIMIT) {
          const start = Math.max(0,end-LIMIT);
          for (let i = start; i < end; i++)
            logits = forward(tokens[i],i-start,cache,i === end-1);
        } else {
          logits = forward(tokens[end-1],end-1,cache,true);
        }
        if (logitsOnly) { yield logits; return; }
        let best = 0;
        for (let i = 1; i < DIM; i++) if (logits[i] > logits[best]) best = i;
        tokens[end] = best;
        yield best;
      }
    }
    const stream = (prompt,steps=160) => iterate(prompt,steps,false);
    return Object.freeze({config,manifestSha256,stream,
      generate:(prompt,steps=160) => Uint8Array.from(stream(prompt,steps)),
      lastLogits:prompt => iterate(prompt,1,true).next().value});
  }
  const api = Object.freeze({load,sha256,files:FILES,maxBytes:Object.freeze(MAX)});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.BrainV3 = api;
})(globalThis);
