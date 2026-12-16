;(()=>{
const el=document.querySelector('.hero'),sky=document.createElement('canvas')
sky.id='dust';sky.setAttribute('aria-hidden','true');el.prepend(sky)
const g=sky.getContext('2d')
function renderSky(){
 const w=el.clientWidth,h=el.clientHeight
 sky.width=w*1.5;sky.height=h*1.5;g.scale(1.5,1.5)
 let s=9123,r=()=> (s=s*16807%2147483647)/2147483647
 for(let i=0;i<w*h/770;i++){
  const x=r()*w,y=r()*h,br=r()**5
  g.fillStyle=r()<.5?'#e1caff':'#ffcead'
  g.globalAlpha=.095+br*.55
  g.beginPath();g.arc(x,y,.23+br*.63,0,Math.PI*2);g.fill()
  if(br>.972){g.globalAlpha=.22;g.fillRect(x-3,y-.25,6,.5);g.fillRect(x-.25,y-3,.5,6)}
 }
 const v=document.querySelector('#proof .visual').getBoundingClientRect(),base=el.getBoundingClientRect()
 const x0=v.left-base.left,y0=v.top-base.top
 g.save();g.translate(x0,y0);g.scale(v.width/560,v.height/262)
 g.globalCompositeOperation='lighter'
 for(let i=0;i<3200;i++){
   let t=r(),u=t*1.78-1.09
   let x=398+440*Math.sin(u),y=131+172*Math.cos(u)-200*Math.sin(u)
   let spread=(r()+r()+r()-1.5)*(12+48*Math.cos(u))
   x+=spread*.44;y+=spread
   let fade=Math.min(1,Math.abs(y-131)/135)*Math.min(1,Math.abs(y-314)/80+.07)
   g.globalAlpha=(.015+.39*r()**5)*fade
   g.fillStyle=r()<t?'#ff8b4e':'#c581ff'
   g.fillRect(x,y,.4+r(),.4+r())
 }
 g.restore()
}
new ResizeObserver(renderSky).observe(el);renderSky()
})()
;
(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const html = document.documentElement;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  document.addEventListener("keydown", () => html.classList.add("keyboard"), true);
  document.addEventListener("pointerdown", () => html.classList.remove("keyboard"), true);

  // The navigation remains a list of ordinary anchors without JavaScript.
  const header = $(".nav");
  const button = $(".menu-button");
  const links = [...document.querySelectorAll('#sections a[href^="#"]')];
  const sections = links.map(link => $(link.hash));
  const compact = matchMedia("(max-width: 819px)");
  function menu(open) {
    if (open) header.classList.add("interacted");
    button.setAttribute("aria-expanded", String(open));
    $("#sections").inert = compact.matches && !open;
    header.classList.toggle("open", open);
  }
  button.hidden = false;
  menu(false);
  button.addEventListener("click", () => menu(!header.classList.contains("open")));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && header.classList.contains("open")) {
      menu(false);
      button.focus({preventScroll:true});
    }
  });
  const closeOutside = event => {
    if (header.classList.contains("open") && !header.contains(event.target)) menu(false);
  };
  document.addEventListener("pointerdown", closeOutside);
  document.addEventListener("focusin", closeOutside);
  header.addEventListener("click", event => {
    if (!header.classList.contains("open")) return;
    const link = event.target.closest("a");
    if (!link) return;
    menu(false);
    if (link.hash) $(link.hash)?.focus({preventScroll:true});
    else button.focus({preventScroll:true});
  });
  compact.addEventListener("change", () => {
    header.classList.remove("interacted");
    menu(false);
  });

  // Measure only when layout changes. Scrolling compares the cached offsets.
  let offsets = [], current, queued = false;
  function showLocation() {
    queued = false;
    const y = window.scrollY + Math.min(innerHeight * 0.32, 235);
    let next = -1;
    offsets.forEach((start, i) => { if (y >= start) next = i; });
    if (next === current) return;
    if (links[current]) links[current].removeAttribute("aria-current");
    if (links[next]) links[next].setAttribute("aria-current", "location");
    current = next;
  }
  function measure() {
    offsets = sections.map(el => el.getBoundingClientRect().top + scrollY);
    showLocation();
  }
  window.addEventListener("scroll", () => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(showLocation);
    }
  }, {passive:true});
  if ("ResizeObserver" in window) {
    const observer = new ResizeObserver(measure);
    observer.observe($("main"));
    sections.forEach(section => observer.observe(section));
  } else window.addEventListener("resize", measure);
  measure();

  // Always copy the full hexadecimal commitment. Keep its label selectable.
  const copy = $("#root-copy");
  const releaseRoot = $("#root-value").dataset.root;
  const copyStatus = $("#copy-status");
  const errorNote = $(".copy-error");
  let copyTimeout, attempt = 0;
  copy.hidden = false;

  async function copyRoot() {
    try {
      await navigator.clipboard.writeText(releaseRoot);
      return true;
    } catch {
      const field = document.createElement("textarea");
      const focus = document.activeElement;
      field.value = releaseRoot;
      field.className = "sr-only";
      field.readOnly = true;
      document.body.appendChild(field);
      try {
        field.focus({preventScroll:true});
        field.select();
        return document.execCommand("copy");
      } catch {
        return false;
      } finally {
        field.remove();
        if (focus?.isConnected) focus.focus({preventScroll:true});
      }
    }
  }

  copy.addEventListener("click", async () => {
    const id = ++attempt;
    clearTimeout(copyTimeout);
    const ok = await copyRoot();
    if (id !== attempt) return;
    errorNote.hidden = ok;
    copy.classList.toggle("copied", ok);
    $("#root-copy-text").textContent = ok ? "copied" : "retry";
    copyStatus.textContent = ok ? "Full release root copied" : "Copy failed. Open the release file for the full release root.";
    copyTimeout = setTimeout(() => {
      copy.classList.remove("copied");
      $("#root-copy-text").textContent = "copy";
      copyStatus.textContent = "";
    }, 1800);
  });

  // This is a timed illustration of one recorded prediction, not a verifier.
  // Visual replay of the recorded prediction. Times are illustrative.
  const proof=$('#proof'),screen=$('#wave'),c=screen.getContext('2d')
  const steps=[...proof.querySelectorAll('.step')]
  const words=['Start with “th”.','D-S predicts “e”.','A STARK proves the prediction.','Verified on Starknet Sepolia.']
  const starts=[0,2100,4850,7470],stills=[1400,4220,6310,9500],duration=12200
  const {sin,cos,PI,exp,min,max}=Math
  const ramp=(x,a,b)=>{let v=max(0,min(1,(x-a)/(b-a)));return v*v*(3-2*v)}
  let elapsed=reduced.matches?stills[3]:0,shown=true,frame,last=0,stage=-1
  const violet='#c49aff',peach='#ffad6e'
  function glow(x,y,r,hue,a){
    let g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,hue);g.addColorStop(1,hue+'00')
    c.fillStyle=g;c.globalAlpha=a;c.fillRect(x-r,y-r,2*r,2*r)
  }
  function line(color,width,alpha){
    c.globalAlpha=alpha;c.strokeStyle=color;c.lineWidth=width;c.stroke()
  }
  function render(ms){
    const t=ms*.001,u=t*2*PI/12.2
    const i=starts.reduce((p,k,j)=>ms>=k?j:p,0)
    if(i!==stage){
      stage=i;proof.dataset.step=i
      steps.forEach((s,j)=>s.setAttribute('aria-pressed',String(j===i)))
      $('#story').textContent=words[i]
    }
    const enter=ramp(t,.55,2.1),output=ramp(t,2.25,3.8),verify=ramp(t,7.47,8.15)
    const reset=1-ramp(t,11.38,12.2)
    const pulse=ramp(t,4.6,6.1)*(1-ramp(t,6.4,7.75))
    const result=ramp(t,3.27,3.88)*reset
    c.setTransform(3,0,0,3,0,0);c.clearRect(0,0,600,300);c.globalCompositeOperation='lighter'
    c.lineCap=c.lineJoin='round'
    const gradient=c.createLinearGradient(-95,-36,101,47)
    gradient.addColorStop(0,'#9663fa');gradient.addColorStop(.33,'#c796ff');gradient.addColorStop(.61,'#ff99b0');gradient.addColorStop(1,'#ff922f')
    glow(261,133,138,'#9244ff',.19);glow(346,172,137,'#ff672f',.16)
    const strength=.68+.32*enter*reset
    // A single pulse moves along a continuous path.
    for(let side of [-1,1]){
      const x=side<0?96:415,to=side<0?181:504
      const progress=side<0?enter:output,ink=side<0?violet:peach
      const power=side<0?1:result
      c.beginPath();c.moveTo(x,150);c.lineTo(to,150);line(ink,1.35,.35+.33*power)
      c.beginPath();c.moveTo(to-7,145);c.lineTo(to,150);c.lineTo(to-7,155);line(ink,1.3,.4+.5*power)
      let a=sin(PI*progress)
      if(a>.001){
        const x1=x+(to-x)*progress
        const trail=c.createLinearGradient(x1-59,0,x1,0);trail.addColorStop(0,ink+'00');trail.addColorStop(1,ink)
        c.beginPath();c.moveTo(max(x1-59,x),150);c.lineTo(x1,150);line(trail,2,a)
        glow(x1,150,22,ink,a*.65);glow(x1,150,6,'#fff6ff',a)
      }
    }
    c.save();c.translate(300,150)
    const size=1+.025*sin(2*u)+.07*pulse
    c.scale(size,size)
    // Closely spaced contours form one softly twisting luminous ribbon.
    for(let j=0;j<=16;j++){
      const v=j/16
      c.beginPath()
      for(let k=0;k<=180;k++){
        let angle=k*PI/90
        let radius=84+8*sin(angle*3-u*2+v*2)+7*cos(2*angle+u+v*3.1)+v*19+5*sin(angle+u*2)
        let x=cos(angle)*radius,y=sin(angle)*radius
        c.lineTo(x,y)
      }
      line(gradient,j%8===0?1.25:.85,strength*(j%8===0?.81:.31))
    }
    for(let j=0;j<3;j++){
      let a=2*u+2.094*j,r=93.5+8*sin(3*a-u*2+1)+7*cos(2*a+u+1.55)+5*sin(a+u*2)
      glow(r*cos(a),r*sin(a),19,j===0?peach:violet,.38);glow(r*cos(a),r*sin(a),3.7,'#fff0ed',.9)
    }
    glow(0,0,65,'#fe9568',pulse*.31)
    const checked=verify*reset
    if(checked<1){
      c.globalAlpha=1-checked;c.fillStyle='#ffefe7';c.font='500 38px Geist, sans-serif';c.textAlign='center';c.letterSpacing='-1.6px';c.fillText('D-S',0,13)
    }
    if(checked>0){
      c.save();c.scale(.7+.3*checked,.7+.3*checked)
      c.beginPath();c.moveTo(-26,0);c.lineTo(-7,18);c.lineTo(28,-20)
      c.setLineDash([max(.01,checked*81),100]);line('#ffb473',12,.12*checked);line('#ffe4ca',6,checked)
      c.restore()
    }
    c.restore()
    c.font='500 68px Geist, sans-serif';c.textAlign='center';c.letterSpacing='-3px'
    c.globalAlpha=1;c.fillStyle='#ebd9ff';c.fillText('th',51,171)
    glow(548,148,52,peach,.26*result)
    c.globalAlpha=.16+.84*result;c.fillStyle=peach;c.fillText('e',546,171)
    c.globalAlpha=1
  }
  function tick(now){
    if(last && now-last<32){frame=requestAnimationFrame(tick);return}
    if(last)elapsed=(elapsed+min(100,now-last))%duration
    last=now;render(elapsed);frame=requestAnimationFrame(tick)
  }
  function sync(){
    cancelAnimationFrame(frame);last=0
    $('#story').setAttribute('aria-live',reduced.matches?'polite':'off')
    render(elapsed)
    if(shown&&!document.hidden&&!reduced.matches)frame=requestAnimationFrame(tick)
  }
  steps.forEach((s,i)=>{
    s.onclick=()=>{elapsed=stills[i];sync()}
    s.onkeydown=e=>{
      let j=({ArrowLeft:(i+3)%4,ArrowRight:(i+1)%4,Home:0,End:3})[e.key]
      if(Number.isInteger(j)){e.preventDefault();steps[j].focus();steps[j].click()}
    }
  })
  reduced.addEventListener('change',()=>{if(reduced.matches)elapsed=stills[3];sync()})
  new IntersectionObserver(([e])=>{shown=e.isIntersecting;sync()}).observe(proof)
  document.addEventListener('visibilitychange',sync);document.fonts.ready.then(sync);sync()
  // The PDF request occurs only after an explicit click. Keep a direct link available.
  const openViewer = $("#viewer-load");
  const body = $("#viewer-body");
  $("#viewer").hidden = false;
  openViewer.addEventListener("click", () => {
    const open = body.hidden;
    if (open && !body.querySelector("iframe")) {
      const frame = document.createElement("iframe");
      frame.title = $(".paper-title").textContent;
      frame.referrerPolicy = "no-referrer";
      frame.src = body.querySelector("a").href;
      body.appendChild(frame);
    }
    body.hidden = !open;
    openViewer.setAttribute("aria-expanded", String(open));
    openViewer.querySelector("span").textContent = open ? "hide PDF" : "show PDF";
  });
})();

function showMethod(){
 const section = document.querySelector('#method');
 if (location.hash === '#method') section.open = true;
}
window.addEventListener('hashchange',showMethod);
document.querySelector('a[href="#method"]').addEventListener('click',()=>{document.querySelector('#method').open=true});
showMethod();

// Mainnet model registry
(() => {
  const v = document.getElementById("ca-value"), b = document.getElementById("ca-copy");
  if (!v || !b) return;
  const ca = (v.dataset.ca || "").trim();
  if (!ca) return;
  v.textContent = ca.slice(0, 6) + "…" + ca.slice(-4); v.title = ca; b.disabled = false;
  let timer;
  b.addEventListener("click", async () => {
    const status = document.getElementById("registry-status");
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(ca);
      b.textContent = "copied";
      status.textContent = "Registry address copied.";
    } catch {
      status.textContent = "Copy the registry address manually: " + ca;
      b.textContent = "retry";
    }
    timer = setTimeout(() => { b.textContent = "copy"; },1800);
  });
})();
