"use strict";
// Independent reduced-order test, with ideal signed encoder counts. Node 18+.
// 200 Hz controller, serial commands at 50 Hz. Plant parameters are assumptions.
const dt=.005, track=308, mmPerCount=[140*Math.PI/4480,140*Math.PI/4480,1/(12*150.58),1/(12*150.58)];
const clamp=(x,m)=>Math.max(-m,Math.min(m,x));
const rms=a=>Math.sqrt(a.reduce((s,x)=>s+x*x,0)/a.length);
const maxAbs=a=>Math.max(...a.map(Math.abs));
const assert=(flag,reason)=>{if (!flag) throw new Error(reason);};
const speedLimit=[480,480,2.55,2.55];
const fullSpeed=[140*140*Math.PI/60,140*140*Math.PI/60,220/60,220/60];
function trial({feedback=true,sync=true,lock=false,drop=false,rev=false,ratio=0.77,wheel=.82,lag=1}={}){
    const q=[0,0,0,0],v=q.slice(),obs=q.slice(),at=q.slice(),speed=q.slice(),xi=q.slice(),u=q.slice(),stuck=q.slice();
    const data=[];
    const gain=[1,wheel,1,ratio],tau=[.120,.156*lag,.055,.082*lag];
    let fault="",last=0,ref=0,mismatch=0;
    for(let k=0;k<=1700;++k){
        const t=k*dt;
        if(k%4===0&&(!drop||t<2))last=k;
        if(k-last>=30 && !fault)fault="timeout";
        for(let i=0;i<4;i++){
            obs[i]=Math.round(q[i]/mmPerCount[i])*mmPerCount[i];
            speed[i]+=.25*((obs[i]-at[i])/dt-speed[i]);
            at[i]=obs[i];
        }
        const vcmd=t<.5?0:t<3?300:t<5?180:rev&&t<7?-140:0;
        const omega=t>=3&&t<5?.6:0;
        const gap=t<.5?126:t<6?108:118;
        ref+=clamp((126-gap)/2-ref,2.2*dt);
        const err=obs[2]-obs[3];
        mismatch=Math.abs(err)>1.0?mismatch+1:0;
        if(mismatch>=20&&!fault)fault="skew";
        const request=[vcmd-track*omega/2,vcmd+track*omega/2,
            8.0*(ref-obs[2])-(sync?5:0)*err,8.0*(ref-obs[3])+(sync?5:0)*err];
        for(let i=0;i<4;i++){
            const demand=clamp(request[i],speedLimit[i]);
            if(i<2 && demand===0){u[i]=xi[i]=stuck[i]=0;continue;}
            const e=(demand-speed[i])/fullSpeed[i];
            const raw=demand/fullSpeed[i]+((feedback||i>=2)?(.65*e+xi[i]):0);
            const cmd=clamp(raw,.90);
            if((feedback||i>=2) && (raw-cmd)*e<=0)xi[i]=clamp(xi[i]+5.0*dt*e,.45);
            u[i]=cmd;
            stuck[i]=Math.abs(u[i])>.25 && Math.abs(speed[i])<fullSpeed[i]*.012?stuck[i]+1:0;
            if(stuck[i]>=60&&!fault)fault="stall";
        }
        if(fault)u.fill(0);
        data.push({t,vcmd,omega,gap,ref,v:(v[0]+v[1])/2,w:(v[1]-v[0])/track,
                  err:q[2]-q[3],width:126-q[2]-q[3],effort:maxAbs(u),fault});
        for(let i=0;i<4;i++){
            const disturbed=i===1&&t>=1.4&&t<1.9?.68:1;
            v[i]+=(1-Math.exp(-dt/tau[i]))*(fullSpeed[i]*gain[i]*u[i]*disturbed-v[i]);
            if(lock&&i===3&&t>=2)v[i]=0;
            q[i]+=dt*v[i];
            if(i>=2)q[i]=Math.min(21,Math.max(0,q[i]));
        }
    }
    return data;
}
function metrics(data){
    const straight=data.filter(d=>d.t>=1&&d.t<3);
    const turning=data.filter(d=>d.t>=3.5&&d.t<5);
    const stop=data.find(d=>d.fault);
    return {straight_mm_s_rms:rms(straight.map(d=>d.v-d.vcmd)),
            yaw_rad_s_rms:rms(turning.map(d=>d.w-d.omega)),
            max_skew_mm:maxAbs(data.map(d=>d.err)),width_at_5_9:data[1180].width,
            final_width_mm:data.at(-1).width, fault:stop?.fault||"none",inhibit_s:stop?.t??null};
}
function bench(){
    const result={};
    for(const [key,options] of Object.entries({feedforward:{feedback:false},independent:{sync:false},coupled:{},jam:{lock:true},silence:{drop:true},reverse:{rev:true}})){
        const rows=trial(options);
        const m=metrics(rows);
        result[key]=m;
        if(key==="jam"||key==="silence"){
            assert(m.fault===(key==="jam"?"stall":"timeout"),key);
            assert(rows.filter(d=>d.fault).every(d=>d.effort===0),"nonzero effort after inhibit");
        }else assert(m.fault==="none",key+" unexpected "+m.fault);
    }
    assert(result.coupled.straight_mm_s_rms<result.feedforward.straight_mm_s_rms,"PI tracking");
    assert(result.coupled.max_skew_mm<result.independent.max_skew_mm,"synchronization");
    assert(Math.abs(result.coupled.final_width_mm-118)<.1,"opening");
    return result;
}
function sweep(){
    const cases=[];
    for(const wheel of [.65,.82,1,1.1])
    for(const ratio of [.65,.77,.90,1,1.1])
    for(const lag of [.7,1,1.35]){
        const p={wheel,ratio,lag};
        const pi=metrics(trial(p));
        const uncoupled=metrics(trial({...p,sync:false}));
        const open=metrics(trial({...p,feedback:false}));
        cases.push({...p,straight_open:open.straight_mm_s_rms,straight_closed:pi.straight_mm_s_rms,
                     yaw_open:open.yaw_rad_s_rms,yaw_closed:pi.yaw_rad_s_rms,
                     skew_independent:uncoupled.max_skew_mm,skew_coupled:pi.max_skew_mm,
                     final_error_mm:pi.final_width_mm-118,fault:pi.fault});
    }
    return cases;
}
if(typeof module!=="undefined" && require.main===module) console.log(JSON.stringify(process.argv.includes("--sweep")?sweep():bench(),null,2));
