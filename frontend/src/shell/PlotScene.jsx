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

function Level({ z, upper }) {
  return <g className={upper ? "plot-upper" : "plot-base"}>
    <Block x={54} y={48} z={z} w={122} d={96} h={48} top="wall" front="cream" side="floor"/>
    <g transform={at(54,144,z) + " skewY(26.565)"}>
      <path d="M0 -48H122V-40H0" fill={tone("paving")}/>
      <rect x="49" y="-37" width="23" height="37" fill={tone("wood")}/>
      <circle cx="67" cy="-17" r="1.6" fill={tone("wall")}/>
      {[11,84].map(x => <g key={x} transform={`translate(${x} -34)`}>
        <rect width="27" height="23" fill={tone("pane")} stroke={tone("trim")} strokeWidth="3"/>
        <path d="M13 0V23M0 8H27" stroke={tone("cream")} strokeWidth="2"/>
        <path d="M-4 -2H31" stroke={tone("roof")} strokeWidth="5"/>
      </g>)}
    </g>
    <g transform={at(176,144,z) + " skewY(-26.565)"}>
      {[14,58].map(x => <g key={x} transform={`translate(${x} -35)`}>
        <rect width="22" height="24" fill={tone("trim")}/>
        <path d="M11 0V24M0 9H22" stroke={tone("wall")} strokeWidth="2"/>
        <path d="M-4 -1H26" stroke={tone("wood")} strokeWidth="5"/>
      </g>)}
    </g>
    {upper && <>
      <Block x={86} y={144} z={z} w={58} d={16} h={4} top="stone" front="roof" side="wood"/>
      <g transform={at(86,160,z+4) + " skewY(26.565)"} stroke={tone("trim")} strokeWidth="2">
        <path d="M0 -16H58M0 -9H58"/>
        {[0,10,20,30,40,50,58].map(x => <path key={x} d={`M${x} 0v-16`}/>)}
      </g>
    </>}
    <Block x={49} y={43} z={z+48} w={132} d={106} h={6} top="paving" front="roof" side="wood"/>
  </g>;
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
      <Block x={49} y={43} z={12} w={132} d={106} h={8} top="paving" front="stone" side="road"/>
      <Block x={93} y={149} z={12} w={35} d={9} h={4} top="cream" front="stone" side="road"/>
      <Level z={20}/><Level z={74} upper/>
      <g className="plot-roof">
        <Block x={54} y={48} z={128} w={122} d={96} h={9} top="cream" front="wall" side="floor"/>
        <Block x={60} y={54} z={136} w={110} d={84} h={1} top="paving" front="floor" side="floor"/>
        <g transform={at(90,85,137)} fill={tone("trim")}>
          <ellipse rx="16" ry="8"/><rect x="-16" y="-22" width="32" height="22"/>
          <ellipse cy="-22" rx="16" ry="8" fill={tone("pane")}/>
          <ellipse cy="-24" rx="9" ry="4"/>
        </g>
      </g>
      {[[197,40,61],[223,40,91],[249,40,125]].map(([x,y,h],i) =>
        <Block key={x} x={x-10} y={y} z={12} w={19} d={19} h={h}
          top={i===2?"wall":"ground"} front={i===2?"roof":"leaf"} side={i===2?"wood":"trim"}/>)}
      <Tree x={36} y={165} scale={1.13}/><Tree x={192} y={164} scale={.8}/><Tree x={227} y={144}/>
    </g>
  </svg>;
}
