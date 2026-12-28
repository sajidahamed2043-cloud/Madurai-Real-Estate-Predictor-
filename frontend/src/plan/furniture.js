// Local coordinates are in metres from each reserved footprint's north-west corner.
export function drawFurniture(items, group, base, box, shape) {
  for (const {kind,x,z,w,d} of items) {
    const block=(a,b,width,depth,y,h,finish)=>
      box(group,{x:x+a,z:z+b,w:width,d:depth},base+y,h,finish);
    const oval=(a,b,rx,rz,y,h,finish)=>
      shape(group,"tank",x+a,base+y+h/2,z+b,rx,h,rz,finish);
    const legs=height=>{
      for(const a of [.06,w-.12]) for(const b of [.06,d-.12])
        block(a,b,.06,.06,0,height,"wood");
    };
    switch(kind) {
      case "sofa":
        legs(.12);
        block(0,0,w,d,.12,.2,"trim");
        for(const a of [0,w-.16]) block(a,0,.16,d,.32,.33,"trim");
        for(let i=0;i<3;i++) {
          const a=.17+i*.59;
          block(a,.2,.57,.64,.32,.16,"pane");
          block(a,0,.57,.2,.32,.52,"trim");
        }
        for(const a of [.22,w-.54]) block(a,.2,.32,.16,.48,.28,"floor");
        break;
      case "table":
        legs(.4);
        block(0,0,w,d,.4,.06,"wood");
        block(.12,.12,.25,.3,.46,.025,"cream");
        break;
      case "bed":
        block(0,0,w,d,0,.3,"wood");
        block(0,0,w,.09,.3,.62,"wood");
        block(.03,.09,w-.06,d-.12,.3,.2,"cream");
        for(const a of [.11,.83]) block(a,.16,.64,.39,.5,.13,"paving");
        block(.02,.62,w-.04,d-.64,.5,.06,"pane");
        block(.02,.65,w-.04,.18,.56,.035,"trim");
        break;
      case "wardrobe":
        block(0,0,w,d-.04,0,2,"wood");
        for(const a of [0,w/2+.01]) block(a,d-.04,w/2-.01,.025,.06,1.91,"floor");
        for(const a of [w/2-.06,w/2+.04]) block(a,d-.015,.02,.015,.84,.32,"trim");
        break;
      case "counter":
        block(0,0,w,d,0,.82,"trim");
        block(0,0,w,d,.82,.075,"paving");
        block(.08,.06,.72,.54,.895,.025,"trim");
        for(const a of [.26,.62]) for(const b of [.2,.46]) oval(a,b,.102,.102,.92,.02,"stone");
        block(w-.79,.1,.69,.45,.895,.025,"stone");
        block(w-.74,.15,.59,.35,.92,.012,"pane");
        block(w-.46,.035,.035,.035,.895,.15,"trim");
        block(w-.46,.035,.035,.18,1.04,.02,"trim");
        break;
      case "toilet":
        block(.025,0,w-.05,.19,0,.88,"cream");
        oval(w/2,.46,.21,.28,0,.44,"cream");
        oval(w/2,.46,.14,.2,.44,.01,"pane");
        oval(w/2,.46,.11,.17,.45,.01,"cream");
        break;
      case "basin":
        block(.04,0,w-.08,d-.04,0,.75,"wood");
        block(0,0,w,d,.75,.08,"cream");
        oval(w/2,.27,.24,.15,.83,.02,"pane");
        block(.31,.02,.04,.13,.83,.12,"trim");
        break;
    }
  }
}
