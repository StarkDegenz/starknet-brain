(()=>{
 const c=document.querySelector('#orbit'),g=c.getContext('2d');
 let seed=501;const r=()=> (seed=seed*16807%2147483647)/2147483647;
 g.globalCompositeOperation="lighter";
 for(let j=0;j<26500;j++){
  const t=r()*Math.PI*2,x=Math.cos(t),y=Math.sin(t),s=Math.sin(3*t),a=r()*6.283,
  radius=(20+16*s)*(r()<.86?r():r()*3.8),
  u=591+430*x+radius*Math.cos(a),v=224+232*x*y-29*x+radius*Math.sin(a),
  h=(x+1)*.5+r()*.21,sz=.45+1.6*r()**3;
  g.fillStyle=h<.42?'#9252ff':h<.67?'#dd70ff':h<.98?'#ff733a':'#ffc568';
  g.globalAlpha=(radius>34?.22:.65)*r()+.08;
  g.fillRect(u,v,sz,sz)
 }
})();
