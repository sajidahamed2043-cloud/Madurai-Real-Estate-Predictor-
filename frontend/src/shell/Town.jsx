import React from "react";

const paint = name => "var(--house-" + name + ")";

function Building({ x, height, width, pitched }) {
  const rows = Math.floor((height - 5) / 16);
  return <g transform={`translate(${x} ${136 - height})`}>
    <rect width={width} height={height} fill={paint(pitched ? "wall" : "cream")}/>
    <path d={`M${width} 0l12 5v${height}h-12Z`} fill={paint("paving")}/>
    {pitched
      ? <path d={`M-4 0l${width/2+4}-16L${width+5} 0Z`} fill={paint("roof")}/>
      : <rect x="-2" y="-4" width={width+6} height="5" fill={paint("stone")}/>}
    {Array.from({length: rows}, (_, i) =>
      <g key={i} transform={`translate(7 ${7+i*16})`} fill={paint("pane")}>
        <rect width="7" height="9"/><rect x="15" width="7" height="9"/>
        {width > 50 && <rect x="30" width="7" height="9"/>}
      </g>)}
  </g>;
}

export function Town() {
  return <g>
    <path fill={paint("sky")} d="M-44 148V61Q18-24 123 3Q202-27 298-9T484 2Q570-9 614 57V148Z"/>
    <circle cx="458" cy="36" r="25" fill={paint("wall")}/>
    <g className="town-clouds" fill={paint("cream")}>
      <path d="M12 34q-1-15 15-13q12-26 34-3q20-6 22 16Z"/>
      <path d="M100 13q2-12 14-10q12-18 26 0q15-2 16 10Z"/>
      <path d="M473 53q3-12 15-11q10-22 31-5q17-5 21 16Z"/>
    </g>
    <path fill={paint("ground")} opacity=".5" d="M-44 105Q29 46 99 78T251 57T395 85T614 80V152H-44Z"/>
    <g opacity=".82">
      {[[ -40,42,51,true ],[21,66,41],[72,45,38,true],[119,84,54],
        [180,47,44],[366,64,43],[410,46,50,true],[475,72,38],[523,91,54],[577,43,41,true]]
        .map(([x,h,w,p]) => <Building key={x} x={x} height={h} width={w} pitched={p}/>)}
    </g>
    <path fill={paint("ground")} d="M-44 142q37-29 94-13t85-3H462q61-22 152 12v25L614 235 488 212 280 105 64 192-44 164Z"/>
    <path fill={paint("road")} d="M-44 85L464 339V385L-44 131Z"/>
    <path d="M-44 108L420 340" stroke={paint("cream")} strokeWidth="3" strokeDasharray="16 10"/>
  </g>;
}

function Wheel({ x, y }) {
  return <g transform={`translate(${x} ${y}) skewY(26.565)`}>
    <circle r="7" fill={paint("trim")}/>
    <circle r="3" fill={paint("paving")}/>
  </g>;
}

export function AutoRickshaw() {
  return <g transform="translate(65 163)">
    <g className="town-auto">
      <ellipse cx="2" cy="-1" rx="37" ry="11" transform="rotate(24)" fill={paint("trim")} opacity=".25"/>
      <Wheel x={23} y={2}/>
      <path d="M-31-37l17-8 35 17 9 19-17 9-44-22Z" fill={paint("trim")}/>
      <path d="M-31-32l35 17 9 15-1 10-43-21Z" fill={paint("floor")}/>
      <path d="M-30-32l33 16 6 14-39-19Z" fill={paint("trim")}/>
      <path d="M-12-21l12 6 5 10-17-8Z" fill={paint("sky")}/>
      <path d="M4-16l17-9 8 16-16 9Z" fill={paint("pane")} stroke={paint("trim")} strokeWidth="2"/>
      <path d="M12 0l18-9v12l-18 9Z" fill={paint("wall")}/>
      <path d="M-31-37l17-8 36 17-18 9Z" fill={paint("road")}/>
      <path d="M-30-16L10 4" stroke={paint("wood")} strokeWidth="2"/>
      <circle cx="21" cy="1" r="3" fill={paint("cream")} stroke={paint("wood")}/>
      <Wheel x={-21} y={-6}/><Wheel x={12} y={10}/>
    </g>
  </g>;
}
