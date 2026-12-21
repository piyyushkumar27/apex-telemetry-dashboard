export function formatLapTime(seconds:number):string{
 if(!Number.isFinite(seconds)||seconds<0)return '—';
 const minutes=Math.floor(seconds/60),rest=(seconds%60).toFixed(3).padStart(6,'0');
 return `${minutes}:${rest}`;
}
/** Non-negative gap behind the quickest value; never emits a negative gap. */
export function formatGapBehind(seconds:number,fastest:number):string{
 if(!Number.isFinite(seconds)||!Number.isFinite(fastest))return '—';
 const gap=Math.max(0,seconds-fastest);
 return gap<=0.0005?'LEADER':`+${gap.toFixed(3)} s`;
}
