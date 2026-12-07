// 人工椅体解剖规则：前景颜色来自电影，座面深度、隐藏背面及四腿形状是作者假设。
export const PARTS=['seat_shell','seat_cushion','backrest','left_wing','right_wing','left_armrest','right_armrest','leg_front_left','leg_front_right','leg_back_left','leg_back_right'];
export function classify(x,y,z){
 // 坐标按总宽、高、深归一化；前方为 +Z。不同部件具有不同截面，不挤出整张轮廓。
 const a=Math.abs(x);
 if(y<=.255){
  const t=Math.max(0,y/.255),rx=.038+.017*t,rz=.045+.018*t;
  for(const side of [-1,1])for(const front of [-1,1]){
   const cx=side*(.31+.045*(1-t)),cz=front*(.25+.045*(1-t));
   if(Math.abs(x-cx)<=rx&&Math.abs(z-cz)<=rz)return 'leg_'+(front>0?'front':'back')+'_'+(side<0?'left':'right');
  }
 }
 // 圆角座垫和下方框体分开生成，保持真正的座深与腿下留空。
 if(y>=.315&&y<=.395&&a<=.395&&Math.abs(z-.035)<=.345){
  const edgeX=Math.max(0,a-.335)/.06,edgeZ=Math.max(0,Math.abs(z-.035)-.285)/.06;
  if(edgeX*edgeX+edgeZ*edgeZ<=1)return 'seat_cushion';
 }
 if(y>=.225&&y<=.33&&a<=.414&&z>=-.33&&z<=.39)return 'seat_shell';
 // 靠背略向后倾，上缘圆角；两侧翼部向前包围乘坐空间。
 const backZ=-.335-(y-.35)*.09;
 if(y>=.34&&y<=.975&&Math.abs(z-backZ)<=.058){
  const top=Math.max(0,(y-.92)/.055),side=Math.max(0,(a-.255)/.065);
  if(a<=.32&&top*top+side*side<=1)return 'backrest';
 }
 if(y>=.48&&y<=.985&&a>=.295&&a<=.465){
  const t=(y-.48)/.505,front=-.22+.18*Math.sin(t*Math.PI*.8),outer=.405+.055*Math.sin(t*Math.PI);
  if(a<=outer&&z>=-.435&&z<=front)return x<0?'left_wing':'right_wing';
 }
 // 卷曲扶手采用椭圆横截面和圆端，配合下侧软包，不是贴图平板。
 const armCross=((a-.412)/.10)**2+((y-.455)/.075)**2;
 const end=Math.max(0,Math.abs(z-.045)-.255)/.085;
 const roll=armCross+end*end<=1;
 const panel=a>=.367&&a<=.48&&y>=.265&&y<=.455&&z>=-.215&&z<=.32;
 if(roll||panel)return x<0?'left_armrest':'right_armrest';
 return null;
}

export function buildChair({width,height,depth,resolution}){
 if(![width,height,depth].every(v=>Number.isFinite(v)&&v>=.5&&v<=4)||![16,24,32,40].includes(resolution))throw Error('Unsupported chair dimensions or voxel resolution');
 const cell=Math.max(width,height,depth)/resolution,nx=Math.ceil(width/cell),ny=Math.ceil(height/cell),nz=Math.ceil(depth/cell);
 const parts=Object.fromEntries(PARTS.map(part=>[part,[]]));
 // 共用一个体素格，每个位置只属于一个部件，交接处没有重复立方体。
 for(let iy=0;iy<ny;iy++)for(let ix=0;ix<nx;ix++)for(let iz=0;iz<nz;iz++){
  const x=(ix+.5)*cell-width/2,y=(iy+.5)*cell,z=(iz+.5)*cell-depth/2;
  const xn=x/width,yn=y/height,zn=z/depth,part=classify(xn,yn,zn);if(!part)continue;
  // 部件局部坐标映射到人工标注的源图区域；背面沿用同一区域色彩。
  let u=(xn+.5),v=(1-yn);
  if(part==='backrest'){u=(xn+.32)/.64;v=(.975-yn)/.635;}
  else if(part.endsWith('wing')){u=(Math.abs(xn)-.295)/.17;v=(.985-yn)/.505;}
  else if(part.endsWith('armrest')){u=(zn+.215)/.62;v=(.53-yn)/.265;}
  else if(part.startsWith('seat')){u=(xn+.414)/.828;v=(.39-zn)/.72;}
  else if(part.startsWith('leg')){u=(xn<0?-xn:xn)*2;v=(.255-yn)/.255;}
  parts[part].push({x,y,z,cell,ix,iy,iz,u:Math.max(0,Math.min(.999,u)),v:Math.max(0,Math.min(.999,v))});
 }
 return {parts,cell,width,height,depth,resolution,count:Object.values(parts).reduce((sum,cells)=>sum+cells.length,0)};
}
