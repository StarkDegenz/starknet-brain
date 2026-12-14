// CPU evaluator for the conditional-length experiment. Same integer operations
// as int_ref.Reference. No training, file IO, floating point or supplied states.
// Native vectors only replace bounded integer dot products and requantization.
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstring>
#include <limits>
#include <map>
#include <memory>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>
#if defined(__AVX512VNNI__) && defined(__AVX512BW__)
#include <immintrin.h>
#define VNNI 1
#endif

namespace {
using std::string;
using std::vector;
using byte = int8_t;
using wide = int64_t;
constexpr int D=128, T=256, H=32;

inline wide shift(wide x, int k) {
    return k<0 ? (x+(wide(1)<<(-k-1)))>>(-k) : x*(wide(1)<<k);
}
inline byte clip(wide x) { return byte(std::clamp<wide>(x,-127,127)); }

struct Item { const char *name; const int32_t *p; int count; };
struct Params {
    std::map<string,Item> table;
    const int *get(const string& s, int count) const {
        auto& i=table.at(s);
        if (i.count!=count) throw std::invalid_argument("tensor length");
        return i.p;
    }
    const int *q(const string& path,int n) const { return get("w:"+path,n); }
    const int *e(const string& path,int n) const { return get("e:"+path,n); }
    int act(const string& path) const { return get("a:"+path,1)[0]; }
};

#ifdef VNNI
using V=__m512i;
inline V splat(int x) { return _mm512_set1_epi32(x); }
inline V load(const void* p) { return _mm512_loadu_si512(p); }
inline V four(const byte* p) {
    int a;
    std::memcpy(&a,p,sizeof(a));
    // VNNI byte products are unsigned x signed. Add 128 here and subtract
    // 128*sum(weights) once in the initial accumulator.
    return splat(a ^ int(0x80808080u));
}
inline V scaled(V x,int k) {
    if (k>=0) return _mm512_sllv_epi32(x,splat(k));
    if (k<=-31) return splat(0); // Only used on bounded residuals/gaps/squares.
    return _mm512_srav_epi32(_mm512_add_epi32(x,splat(1<<(-k-1))),splat(-k));
}
inline void store16(byte* p,V x) {
    x=_mm512_max_epi32(x,splat(-127));
    _mm_storeu_si128((__m128i*)p,_mm512_cvtsepi32_epi8(x));
}
#endif

// Each packed 64-byte line holds four columns from sixteen weight rows.
struct Linear {
    int in=0,out=0,skip=0;
    vector<byte> packed;
    vector<int> left,right,bias,k;
    bool short_shift=true;
    void init(const Params& p, const string& path, int ni,int no,int src,
              int residual=-100) {
        in=ni; out=no;
        int dst=path=="token" ? -10 : p.act(path);
        skip=residual==-100 ? 0 : residual-dst;
        auto w=p.q(path+".weight",in*out);
        auto e=p.e(path+".weight",out);
        packed.resize(in*out);
        left.resize(out); right.resize(out); bias.resize(out); k.resize(out);
        for (int j=0;j<out;++j) {
            k[j]=e[j]+src-dst;
            // Under this bound a biased/requantized dot + skip fits int32:
            // 512*127^2*128 + 127*2^18 < 2^31. Rare large shifts use int64.
            if (k[j]<-30 || k[j]>7) short_shift=false;
            left[j]=std::max(k[j],0);
            right[j]=std::max(-k[j],0);
            for (int i=0;i<in;++i) {
                int x=w[j*in+i];
                packed[(j/16)*in*16 + (i/4)*64 + (j%16)*4 + i%4]=byte(x);
                bias[j]-=128*x;
            }
        }
        if (short_shift)
            for (int j=0;j<out;++j) bias[j]+=(1<<right[j])>>1;
    }

#ifdef VNNI
    template<int M>
    void tile(const byte *x,byte *y, int *head) const {
        for (int j=0;j<out;j+=16) {
            V acc[M];
            for (auto& a:acc) a=load(bias.data()+j);
            for (int i=0;i<in;i+=4) {
                V wt=load(packed.data()+j*in+16*i);
                for (int r=0;r<M;++r)
                    acc[r]=_mm512_dpbusd_epi32(acc[r],four(x+r*in+i),wt);
            }
            if (!short_shift) {
                for (int r=0;r<M;++r) {
                    int dots[16];
                    _mm512_storeu_si512(dots,acc[r]);
                    for (int l=0;l<16;++l) finish(dots[l],r,j+l,y,head);
                }
                continue;
            }
            V l=load(left.data()+j), h=load(right.data()+j);
            for (int r=0;r<M;++r) {
                V a=_mm512_sllv_epi32(_mm512_srav_epi32(acc[r],h),l);
                int o=r*out+j;
                if (head) _mm512_storeu_si512(head+o,a);
                else {
                    if (add_skip) {
                        auto b=_mm_loadu_si128((const __m128i*)(y+o));
                        a=_mm512_add_epi32(a,scaled(_mm512_cvtepi8_epi32(b),skip));
                    }
                    store16(y+o,a);
                }
            }
        }
    }
#endif
    bool add_skip=false;
    void finish(int dot,int r,int j,byte *y,int *head) const {
        wide a=shift(dot,k[j]);
        int o=r*out+j;
        if (head) head[o]=int32_t(a);
        else y[o]=clip(a+(add_skip ? shift(y[o],skip) : 0));
    }
    void run(const byte *x,int n,byte *y,int *head=nullptr) const {
#ifdef VNNI
        while (n>=8) {
            tile<8>(x,y,head);
            n-=8; x+=8*in;
            if (head) head+=8*out;
            else y+=8*out;
        }
        for (int r=0;r<n;++r)
            tile<1>(x+r*in,head ? nullptr : y+r*out,head ? head+r*out : nullptr);
#else
        for (int r=0;r<n;++r) for (int j=0;j<out;++j) {
            int sum=0;
            for (int i=0;i<in;++i)
                sum+=x[r*in+i]*packed[(j/16)*in*16 + (i/4)*64 + (j%16)*4 + i%4];
            finish(sum,r,j,y,head);
        }
#endif
    }
};

struct Norm {
    const int *gamma,*exponent,*rsqrt;
    int dst,eps;
    void init(const Params& p,const string& name) {
        gamma=p.q(name+".weight",D); exponent=p.e(name+".weight",D);
        dst=p.act(name); eps=p.act("eps:"+name);
        rsqrt=p.get("rsqrt",256);
    }
    void run(const byte *in,int n,byte *out) const {
        for (int row=0; row<n; ++row,in+=D,out+=D) {
            int sum=0;
            for (int j=0;j<D;++j) sum+=in[j]*in[j];
            unsigned z=std::max(1,2*sum+eps);
            int s=(std::bit_width(z)-1)/2;
            int a=int((wide(z)<<14)>>(2*s));
            wide u=rsqrt[(a-16384)/192];
            int v=int((u*((wide(3)<<42)-a*u*u)+(wide(1)<<42))>>43);
            for (int j=0;j<D;++j)
                out[j]=clip(shift(wide(in[j])*v*gamma[j],exponent[j]-10-s-dst));
        }
    }
};

inline int index_of(int delta,int k) {
    return int(std::min<wide>(255,shift(delta,k)));
}

#ifdef VNNI
// Floor division for nonnegative 25-bit numerators and d <= 256*32767.
// floor(2^32/d) underestimates each quotient by at most one. Test the
// integer remainder to restore that last unit exactly.
inline V divide(V n,int d,V multiplier) {
    V a=_mm512_mul_epu32(n,multiplier);
    V b=_mm512_mul_epu32(_mm512_srli_epi64(n,32),multiplier);
    V q=_mm512_mask_blend_epi32(0xaaaa,_mm512_srli_epi64(a,32),b);
    V rem=_mm512_sub_epi32(n,_mm512_mullo_epi32(q,splat(d)));
    return _mm512_mask_add_epi32(q,_mm512_cmpge_epi32_mask(rem,splat(d)),q,splat(1));
}

void attention(const byte *qkv,int n,int first,int k,const int *lut,byte *out) {
    int blocks=(n+15)/16;
    alignas(64) V keys[16][8],bias[16],scores[16];
    alignas(64) int16_t values[T/2][H][2],prob[T];
    for (int h=0;h<D;h+=H) {
        // Group K by 16 time steps for VNNI, and V by pairs of time steps.
        for (int b=0;b<blocks;++b) {
            int indices[16];
            for (int l=0;l<16;++l) indices[l]=std::min(n-1,b*16+l)*3*D;
            V sum=splat(0);
            for (int i=0;i<8;++i) {
                keys[b][i]=_mm512_i32gather_epi32(load(indices),qkv+D+h+4*i,1);
                sum=_mm512_dpbusd_epi32(sum,splat(int(0x80808080u)),keys[b][i]);
            }
            bias[b]=_mm512_sub_epi32(splat(0),sum);
        }
        for (int t=0;t<n;t+=2) {
            auto a=qkv+(3*t+2)*D+h;
            auto b=(t+1<n) ? a+3*D : a;
            for (int j=0;j<H;++j) {
                values[t/2][j][0]=a[j];
                values[t/2][j][1]=b[j];
            }
        }
        for (int t=first;t<n;++t) {
            int last=t/16;
            __mmask16 end=(1u<<((t%16)+1))-1;
            V mx=splat(std::numeric_limits<int>::min());
            auto q=qkv+t*3*D+h;
            for (int b=0;b<=last;++b) {
                V s=bias[b];
                for (int i=0;i<8;++i) s=_mm512_dpbusd_epi32(s,four(q+4*i),keys[b][i]);
                scores[b]=s;
                mx=_mm512_mask_max_epi32(mx,b<last ? 0xffff : end,mx,s);
            }
            V maximum=splat(_mm512_reduce_max_epi32(mx)),sum=splat(0);
            for (int b=0;b<=last;++b) {
                V ix=scaled(_mm512_sub_epi32(maximum,scores[b]),k);
                ix=_mm512_min_epi32(ix,splat(255));
                V w=_mm512_mask_i32gather_epi32(splat(0),b<last ? 0xffff : end,ix,lut,4);
                sum=_mm512_add_epi32(sum,w);
                scores[b]=w;
            }
            int den=_mm512_reduce_add_epi32(sum);
            V multiplier=splat(int((wide(1)<<32)/den));
            for (int b=0;b<=last;++b) {
                V num=_mm512_add_epi32(_mm512_slli_epi32(scores[b],9),splat(den/2));
                _mm256_storeu_si256((__m256i*)(prob+16*b),
                                    _mm512_cvtepi32_epi16(divide(num,den,multiplier)));
            }
            V a=splat(256),b=splat(256);
            for (int i=0;i<=t;i+=2) {
                V pair=splat(prob[i] | (int(prob[i+1])<<16));
                a=_mm512_dpwssd_epi32(a,pair,load(values[i/2]));
                b=_mm512_dpwssd_epi32(b,pair,load(values[i/2]+16));
            }
            store16(out+t*D+h,_mm512_srai_epi32(a,9));
            store16(out+t*D+h+16,_mm512_srai_epi32(b,9));
        }
    }
}
#else
void attention(const byte *qkv,int n,int first,int k,const int *lut,byte *out) {
    for (int h=0;h<D;h+=H) for (int t=first;t<n;++t) {
        int scores[T]{},mix[H]{};
        for (int i=0;i<=t;++i) for (int j=0;j<H;++j)
            scores[i]+=qkv[3*t*D+h+j]*qkv[(3*i+1)*D+h+j];
        int mx=*std::max_element(scores,scores+t+1),den=0;
        for (int i=0;i<=t;++i) {
            scores[i]=lut[index_of(mx-scores[i],k)];
            den+=scores[i];
        }
        for (int i=0;i<=t;++i) {
            int p=(scores[i]*512+den/2)/den;
            for (int j=0;j<H;++j) mix[j]+=p*qkv[(3*i+2)*D+h+j];
        }
        for (int j=0;j<H;++j) out[t*D+h+j]=clip(shift(mix[j],-9));
    }
}
#endif

struct Memory {
    vector<byte> subkeys,values;
    int scale;
    void init(const Params& p,const string& ff) {
        scale=p.act(ff+".query")+p.act(ff+".subkeys");
        auto align=[&](const string& path, const string& suffix,int rows,vector<byte>& a) {
            auto x=p.q(path+suffix,rows*64),e=p.e(path+suffix,rows);
            int dst=p.act(path);
            a.resize(rows*64);
            for (int i=0;i<rows*64;++i) a[i]=clip(shift(x[i],e[i/64]-dst));
        };
        align(ff+".subkeys","",512,subkeys);
        align(ff+".values",".weight",65536,values);
    }
    static void select(const int *s,int *ids) {
        std::iota(ids,ids+256,0);
        std::partial_sort(ids,ids+16,ids+256,[&](int a,int b) {
            return s[a]==s[b] ? a<b : s[a]>s[b];
        });
    }
    void run(const byte *q,int n,const int *lut,byte *out) const {
        for (int row=0;row<n;++row,q+=128,out+=64) {
            int a[2][256]{},ids[2][256],joint[256],best[256],mix[64]{};
            for (int b=0;b<2;++b) {
                for (int i=0;i<256;++i) for (int j=0;j<64;++j)
                    a[b][i]+=q[b*64+j]*subkeys[(b*256+i)*64+j];
                select(a[b],ids[b]);
            }
            for (int i=0;i<256;++i) joint[i]=a[0][ids[0][i/16]]+a[1][ids[1][i%16]];
            select(joint,best);
            int w[16],den=0;
            for (int i=0;i<16;++i) {
                w[i]=lut[index_of((joint[best[0]]-joint[best[i]])*23,scale)];
                den+=w[i];
            }
            for (int i=0;i<16;++i) {
                int p=(w[i]*512+den/2)/den;
                int id=ids[0][best[i]/16]*256+ids[1][best[i]%16];
                for (int j=0;j<64;++j) mix[j]+=p*values[id*64+j];
            }
            for (int j=0;j<64;++j) out[j]=clip(shift(mix[j],-9));
        }
    }
};

struct Layer {
    Norm n1,n2;
    Linear qkv,proj,up,down;
    Memory mem;
    int att_shift,square=0;
    int init(const Params& p,int i,int src,bool memory) {
        string path="blocks."+std::to_string(i),att=path+".attn",ff=path+".ff";
        n1.init(p,path+".n1"); n2.init(p,path+".n2");
        qkv.init(p,att+".qkv",D,3*D,n1.dst);
        int eq=p.act(att+".qkv"), mid=p.act(att+".out");
        att_shift=2*eq+2;
        proj.init(p,att+".out",D,D,eq,src);
        proj.add_skip=down.add_skip=true;
        if (memory) {
            up.init(p,ff+".query",D,D,n2.dst);
            mem.init(p,ff);
            down.init(p,ff+".project",64,D,p.act(ff+".values"),mid);
            return p.act(ff+".project");
        }
        up.init(p,ff+".up",D,512,n2.dst);
        square=2*p.act(ff+".up")-p.act(ff+".square");
        down.init(p,ff+".down",512,D,p.act(ff+".square"),mid);
        return p.act(ff+".down");
    }
};

struct Scratch {
    byte x[T*D],qkv[T*3*D],y[T*D],ff[T*512];
};

struct Model {
    vector<Layer> layers;
    Norm tail;
    Linear head;
    const int *lut;
    vector<byte> initial;
    Model(const Params& p,int depth):layers(depth),initial(T*128*4*D) {
        lut=p.get("exp2",256);
        int embed=p.act("embed"),src=embed;
        for (int i=0;i<depth;++i) src=layers[i].init(p,i,src,depth==2 && i==1);
        tail.init(p,"norm");
        head.init(p,"token",D,D,tail.dst);
        // Initial x and first-layer QKV depend only on a byte and its local
        // position. Precompute every combination from weights, never from text.
        auto tok=p.q("token.weight",128*D), te=p.e("token.weight",128);
        auto pos=p.q("position.weight",T*D), pe=p.e("position.weight",T);
        auto tmp=std::make_unique<Scratch>();
        for (int b=0;b<128;++b) {
            for (int t=0;t<T;++t) for (int j=0;j<D;++j)
                tmp->x[t*D+j]=clip(shift(tok[b*D+j],te[b]-embed)+shift(pos[t*D+j],pe[t]-embed));
            layers[0].n1.run(tmp->x,T,tmp->y);
            layers[0].qkv.run(tmp->y,T,tmp->qkv);
            for (int t=0;t<T;++t) {
                byte *r=initial.data()+(t*128+b)*4*D;
                std::memcpy(r,tmp->x+t*D,D);
                std::memcpy(r+D,tmp->qkv+t*3*D,3*D);
            }
        }
    }
    void forward(const uint8_t *ids,int n,bool last,int *out,Scratch& s) const {
        for (int t=0;t<n;++t) {
            const byte *r=initial.data()+(t*128+ids[t])*4*D;
            std::memcpy(s.x+t*D,r,D);
            std::memcpy(s.qkv+t*3*D,r+D,3*D);
        }
        int start=last ? n-1 : 0;
        for (const Layer& l:layers) {
            if (&l!=&layers.front()) {
                l.n1.run(s.x,n,s.y);
                l.qkv.run(s.y,n,s.qkv);
            }
            // In the final block earlier K,V still matter. Earlier outputs
            // cannot influence the last logit after the attention operation.
            int first=&l==&layers.back() ? start : 0;
            int m=n-first;
            byte *x=s.x+first*D;
            attention(s.qkv,n,first,l.att_shift,lut,s.y);
            l.proj.run(s.y+first*D,m,x);
            l.n2.run(x,m,s.y);
            if (l.mem.values.empty()) {
                l.up.run(s.y,m,s.ff);
                for (int j=0;j<m*512;++j) {
                    int a=std::max(0,int(s.ff[j]));
                    s.ff[j]=clip(shift(a*a,l.square));
                }
            } else {
                l.up.run(s.y,m,s.qkv);
                l.mem.run(s.qkv,m,lut,s.ff);
            }
            l.down.run(s.ff,m,x);
        }
        tail.run(s.x+start*D,n-start,s.y);
        head.run(s.y,n-start,nullptr,out);
    }
};
}

extern "C" const char* kernel() {
#ifdef VNNI
    return "avx512-vnni";
#else
    return "scalar";
#endif
}
extern "C" Model *create(int depth,int count,const Item *items) {
    try {
        if (depth!=2 && depth!=4) return nullptr;
        Params p;
        for (int i=0;i<count;++i) p.table.emplace(items[i].name,items[i]);
        return new Model(p,depth);
    } catch (...) { return nullptr; }
}
extern "C" void destroy(Model *m) { delete m; }
extern "C" int run(const Model *m,const uint8_t *ids,int batch,int n,int last,
                   int threads,int *out) {
    if (!m || batch<1 || batch>4096 || n<1 || n>T || threads<1 || threads>4) return 1;
    if (*std::max_element(ids,ids+batch*n)>=128) return 2;
    int stride=last ? D : n*D;
#ifdef _OPENMP
#pragma omp parallel num_threads(threads)
#endif
    {
        Scratch s;
#ifdef _OPENMP
#pragma omp for schedule(static)
#endif
        for (int i=0;i<batch;++i) m->forward(ids+i*n,n,last,out+i*stride,s);
    }
    return 0;
}
