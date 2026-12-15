"use strict";
// Compare the connector assignment to the GPIO initialization in target.c.
// This test does not check a package drawing, the physical PCB or the AF matrix.
function check_io(table, source) {
    source = source.replace(/\s+/g," ");
    const ok=(v,why)=>{if(!v)throw new Error(why);};
    const pads=new Map(), gpio=new Map(), owners=new Map(), lines={};
    const init=(p,n,mode,af,pull)=>{
        const pin="P"+p+Number(n);
        ok(!gpio.has(pin),"Duplicate init "+pin);
        gpio.set(pin,[Number(mode),Number(af),Number(pull)]);
    };
    for (const row of source.matchAll(/gpio\(GPIO([ABCDE]),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)\);/g))init(...row.slice(1));
    for (const match of source.matchAll(/for \(unsigned (\w)\s*=\s*(\d+);\s*\1\s*(<=?)\s*(\d+);\s*\+\+\1\) gpio\(GPIO([ABCDE]),\s*\1,\s*(\d+),\s*(\d+),\s*(\d+)\);/g)){
        const [, , start,cond,end,port,mode,af,pull]=match;
        for(let i=+start; i<+end+(cond==="<="?1:0); i++)init(port,i,mode,af,pull);
    }
    const pins=table.trim().split(/\r?\n/).slice(1);
    for(const row of pins) {
        const [j,n,net,pin,func,dir]=row.split(",");
        ok(dir && !pads.has(j+"."+n),"Duplicate or missing pin "+row);
        pads.set(j+"."+n,net);
        lines[j]=(lines[j]||0)+1;
        if(!/^P[A-E]\d+$/.test(pin))continue;
        ok(!owners.has(pin)||owners.get(pin)===net,"Collision "+pin);
        owners.set(pin,net);
        if(func==="SWD")continue;
        const data=gpio.get(pin);
        ok(data,"Missing init "+pin);
        const alt=func.match(/_AF(\d+)$/);
        const mode=alt?2:dir==="out"?1:0;
        ok(data[0]===mode && data[1]===(alt?+alt[1]:0),"mode or AF "+pin);
        if(j==="J4")ok(data[2]===2,"Require permit input pull-down "+pin);
        if(j==="J10")ok(data[2]===1,"Require NC limit input pull-up "+pin);
    }
    for(const pin of gpio.keys())ok(owners.has(pin),"Orphan init "+pin);
    [20,2,3,3,5,4,4,4,4,5].forEach((n,i)=>{
        const j="J"+(i+1);
        ok(lines[j]===n,"Contact count "+j);
        for(let k=1;k<=n;k++)ok(pads.has(j+"."+k),"Missing contact "+j);
    });
    const order=["ENC_5V","WL_B","WL_A","WR_B","WR_A","GL_B","GL_A","GR_B","GR_A","ENC_3V3"];
    for(let k=1;k<=20;k++)ok(pads.get("J1."+k)===(k%2?order[(k-1)/2]:"GND"),"IDC pin "+k);
    ok(/counter\[4\]\s*=\s*\{TIM2, TIM3, TIM4, TIM1\}/.test(source),"Counter ordering");
    const counts=64000000/20000, brr=Math.round(64000000/115200);
    return {contacts:pads.size,connectors:Object.keys(lines).length,application_gpio:gpio.size,
            swd_gpio:owners.size-gpio.size,assumed_timer_hz:64000000,pwm_period_counts:counts,
            uart_brr:brr,baud_actual:64000000/brr,baud_divider_error_percent:100*(64000000/brr/115200-1),
            max_encoder_counts_per_5ms:[140*4480/60*.005,220*1806.96/60*.005]};
}
if(typeof module!=="undefined" && require.main===module){
    const fs=require("fs");
    const read=path=>fs.readFileSync(__dirname+"/../"+path,"utf8");
    console.log(JSON.stringify(check_io(read("interfaces.csv"),read("firmware/target.c")),null,2));
}
