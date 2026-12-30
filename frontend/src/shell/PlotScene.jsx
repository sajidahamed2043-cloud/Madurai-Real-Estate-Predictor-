import React from "react";

const tone = name => "var(--house-" + name + ")";
const at = (x, y, z = 0) => `translate(${x-y} ${(x+y)*0.5-z})`;

function Block({ x, y, z = 0, w, d, h, top, front, side }) {
  return <g transform={at(x,y,z)}>
    <path fill={tone(front)} transform={at(0,d)}
      d={`M0 0l${w} ${w/2}v-${h}l-${w} ${-w/2}Z`} />
    <path fill={tone(side)} transform={at(w,0)}
      d={`M0 0l-${d} ${d/2}v-${h}l${d} ${-d/2}Z`} />
    <rect transform={`translate(0 ${-h}) matrix(1 .5 -1 .5 0 0)`}
      width={w} height={d} fill={tone(top)} />
  </g>;
}

function Tree({ x, y, scale = 1 }) {
  return <g transform={at(x,y) + " scale(" + scale + ")"}>
    <ellipse cx="6" rx="19" ry="7" fill={tone("trim")} opacity=".22"/>
    <path d="M0 0V-40" stroke={tone("wood")} strokeWidth="5"/>
    <ellipse cy="-37" rx="16" ry="24" fill={tone("leaf")}/>
    <ellipse cx="-5" cy="-42" rx="12" ry="20" fill={tone("lime")}/>
    <path d="M0 -8V-41m0 14l-9 -9m9 4l7 -7" stroke={tone("trim")} strokeWidth="2" fill="none"/>
  </g>;
}

function Drop({ delay, children }) {
  return <g className="brick-drop" style={{ animationDelay: delay + "ms" }}>{children}</g>;
}

function Brick({ x, y, z, w, d, delay, roof = false }) {
  const h = roof ? 12 : 18;
  const color = roof ? "roof" : "wall";
  return <Drop delay={delay}>
    <Block x={x} y={y} z={z} w={w} d={d} h={h}
      front={roof ? "wood" : "cream"} side={roof ? "trim" : "floor"} top={color}/>
    <g transform={at(x,y,z+h)}>
      <path d={`M0 0l${w} ${w/2} -${d} ${d/2} -${w} ${-w/2}Z`}
        stroke={tone("stone")} strokeWidth=".7" fill="none"/>
      {Array.from({length: Math.floor(w/16)}, (_,i) =>
        Array.from({length: Math.floor(d/16)}, (_,j) =>
          <g key={i+"-"+j} transform={at(9+i*16,9+j*16)}>
            <ellipse rx="6" ry="3" fill={tone(roof ? "wood" : "floor")}/>
            <rect x="-6" y="-4" width="12" height="4" fill={tone(roof ? "wood" : "floor")}/>
            <ellipse cy="-4" rx="6" ry="3" fill={tone(roof ? "floor" : "cream")}/>
          </g>))}
    </g>
  </Drop>;
}

function WindowBlock({ side = false, offset, delay }) {
  const x = side ? 168 : 38+offset;
  const y = side ? 154-offset-32 : 136;
  return <Drop delay={delay}>
    <g transform={at(side ? 186 : x,side ? y+32 : 154,38) + (side ? " skewY(-26.565)" : " skewY(26.565)")}>
      <rect y="-36" width="32" height="36" fill={tone("trim")}/>
      <rect x="3" y="-33" width="26" height="30" fill={tone("pane")}/>
      <path d="M4 -32H27L4 -9Z" fill={tone("sky")} opacity=".45"/>
      <path d="M16 -33V-3M3 -18H29" stroke={tone("cream")} strokeWidth="2"/>
    </g>
  </Drop>;
}

function BrickHouse() {
  // The front and right runs leave real gaps for the inserts.
  return <>
    {[0,1,2,3,4].map(row => {
      const z = 20 + row*18;
      const delay = 100 + row*380;
      const solid = row === 0 || row >= 3;
      const front = row === 4 ? [[0,48],[48,52],[100,48]]
        : solid ? [[0,32],[32,26],[90,28],[118,30]] : [[0,16],[48,10],[90,10],[132,16]];
      const side = solid ? [[18,32],[50,32],[82,32]] : [[18,16],[66,16]];
      return <g key={row}>
        {[0,1,2].map(i => <Brick key={i} x={38+i*44} y={40} z={z} w={43} d={18} delay={delay+i*42}/>)}
        <Brick x={38} y={58} z={z} w={18} d={78} delay={delay+90}/>
        {/* Paint the far end first so brick ends stay behind the next course. */}
        {side.reverse().map(([start,len],i) => <Brick key={"side"+i} x={168} y={154-start-len} z={z}
          w={18} d={len-.7} delay={delay+110+i*48}/>)}
        {front.map(([start,len],i) => <Brick key={"front"+i} x={38+start} y={136} z={z}
          w={len-.7} d={18} delay={delay+165+i*55}/>)}
      </g>;
    })}
    <WindowBlock side offset={82} delay={2040}/>
    <WindowBlock side offset={34} delay={2190}/>
    <WindowBlock offset={16} delay={2340}/>
    <WindowBlock offset={100} delay={2490}/>
    <Drop delay={2660}>
      <g transform={at(96,154,20) + " skewY(26.565)"}>
        <rect width="32" y="-72" height="72" fill={tone("wood")}/>
        <rect x="3" y="-69" width="26" height="69" stroke={tone("trim")} strokeWidth="4" fill={tone("roof")}/>
        <rect x="7" y="-61" width="18" height="19" fill={tone("pane")} stroke={tone("cream")} strokeWidth="2"/>
        <circle cx="23" cy="-29" r="2.6" fill={tone("wall")}/>
      </g>
    </Drop>
    <Brick x={32} y={33} z={110} w={160} d={128} roof delay={3090}/>
  </>;
}

export default function PlotScene() {
  return <svg className="plot-scene" viewBox="0 -26 570 365" aria-hidden="true">
    <g transform="translate(280 68)">
      <g transform="matrix(1 .5 -1 .5 0 0)" stroke="var(--color-border)" fill="none">
        {[-40,0,40,80,120,160,200,240,280].map(i =>
          <path key={i} d={`M${i} -52v340M-56 ${i}h370`}/>)}
      </g>
      <Block x={0} y={0} w={260} d={244} h={12} top="ground" front="floor" side="stone"/>
      <g transform={at(0,0,12) + " matrix(1 .5 -1 .5 0 0)"}>
        <rect y="184" width="260" height="60" fill={tone("paving")}/>
        <rect y="191" width="260" height="46" fill={tone("road")}/>
        <path d="M5 214H260" stroke={tone("cream")} strokeWidth="3" strokeDasharray="16 10"/>
        <rect x="8" y="8" width="244" height="168" fill="none" stroke={tone("cream")} strokeDasharray="5 4"/>
        <path d="M110 145V190" stroke={tone("paving")} strokeWidth="31"/>
        <path d="M55 145L176 155 211 115 211 41 158 25Z" fill={tone("trim")} opacity=".28"/>
      </g>
      <Tree x={20} y={59}/><Tree x={28} y={102} scale={.75}/>
      <Block x={34} y={36} z={12} w={156} d={122} h={8} top="paving" front="stone" side="road"/>
      <Block x={93} y={158} z={12} w={35} d={9} h={4} top="cream" front="stone" side="road"/>
      <BrickHouse/>
      {[[197,40,61],[223,40,91],[249,40,125]].map(([x,y,h],i) =>
        <Block key={x} x={x-10} y={y} z={12} w={19} d={19} h={h}
          top={i===2?"wall":"ground"} front={i===2?"roof":"leaf"} side={i===2?"wood":"trim"}/>)}
      <Tree x={36} y={165} scale={1.13}/><Tree x={192} y={164} scale={.8}/><Tree x={227} y={144}/>
    </g>
  </svg>;
}
