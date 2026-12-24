// Portable evaluation of the frozen ridge model. Keep feature order in sync with src.models.
function evaluateDesign(d,v,b) {
  const c=b.config, names=Object.keys(c.bounds);
  if(!c.speeds.includes(v)||Object.keys(d).length!==names.length) throw Error("Unsupported aircraft or speed");
  const u=names.map(k=>{
    const [l,h]=c.bounds[k];
    if (!Number.isFinite(d[k])||d[k]<l||d[k]>h) throw Error("Outside bounds · "+k);
    return (d[k]-l)/(h-l);
  });
  if (d.ar>=11 && d.arm<=.78) throw Error("Reserved challenge region");
  let dist=Infinity;
  for(const p of b.support){
    let sum=0;
    for(let j=0;j<u.length && sum<dist;j++)sum+=(p[j]-u[j])**2;
    dist=Math.min(sum,dist);
  }
  if(Math.sqrt(dist)>b.cutoff) throw Error("Outside training support");
  const {area:s,ar,taper:t,arm:l,battery:bat,vh,vv}=d;
  const span=Math.sqrt(ar*s),root=2*s/span/(1+t);
  const mac=2*root/3*(1+t+t*t)/(1+t);
  const frame=5.58*s**1.59*ar**.71/c.g;
  const pack=c.rail[0]+d.station*(c.rail[1]-c.rail[0]);
  const parts={...c.fixed_kg_m,wing:[.55*frame,.15*mac],tail:[.11*frame,l],body:[.34*frame,.14],battery:[bat,pack]};
  let mass=0, moment=0;
  for(const [m,x] of Object.values(parts)){mass+=m;moment+=m*x;}
  const weight=mass*c.g,cg=moment/mass,frac=cg/mac,qs=.5*c.rho*v*v*s,cl=weight/qs;
  const f=[...names.map(k=>d[k]),v,frac,cl,cl**2/(Math.PI*ar),Math.log(c.rho*v*mac/c.mu),mac/l,
    vh*mac/l,vv*span/l,cl*frac/vh,1/vh,1/s,1/ar,cl*frac,cl/ar];
  const z=f.map((x,j)=>(x-b.mean[j])/b.std[j]);
  const dot=(w,i,offset)=>z.reduce((a,x,j)=>a+x*w[j][i],offset);
  const [alpha,elevator,logcd,cl_a,cm_a,roll_b,cn_b]=b.ym.map((m,i)=>m+b.ys[i]*dot(b.coef,i,b.bias[i]));
  const [trim,flow]=b.intercept.map((off,i)=>dot(b.classifier,i,off)>=0);
  const cd=Math.exp(logcd),ld=cl/cd,power=qs*cd*v/c.efficiency+c.aux_w;
  const range_km=3.6*v*bat*c.wh_kg*(1-c.reserve-c.noncruise)/power,sm=-cm_a/cl_a;
  const errors=[];
  if(!trim||alpha<c.alpha_deg[0]||alpha>c.alpha_deg[1]||Math.abs(elevator)>c.elevator_deg)errors.push("No bounded trim");
  if(!flow)errors.push("Suspect flow");
  if(span>3)errors.push("Span above 3 m");
  if(sm>.20||sm<.05)errors.push("Static margin outside 0.05–0.20 MAC");
  if(cn_b<=0)errors.push("Directional instability");
  if(Math.abs(elevator)>12)errors.push("Elevator beyond 12°");
  if(power>c.limit_w)errors.push("Insufficient power");
  return {mass,weight,span,mac,cg,pack,cl,cd,ld,alpha,elevator,cl_a,cm_a,roll_b,cn_b,sm,power,range_km,parts,feasible:errors.length===0,errors};
}
if(typeof module!=="undefined")module.exports=evaluateDesign;
