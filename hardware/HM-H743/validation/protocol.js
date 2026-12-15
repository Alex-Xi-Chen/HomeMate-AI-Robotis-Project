"use strict";
function crc(data) {
    let v=0xffff;
    for (const b of data) {
        v^=b<<8;
        for (let k=0;k<8;k++) v=((v<<1)^((v&0x8000)?0x1021:0)) & 65535;
    }
    return v;
}
function run(){
    function check(ok) {if(!ok)throw new Error("CRC fixture failure");}
    check(crc([49,50,51,52,53,54,55,56,57])===0x29b1);
    const cmd=new Uint8Array(22), tel=new Uint8Array(54);
    const c=new DataView(cmd.buffer),r=new DataView(tel.buffer);
    cmd.set([0x48,0x37,1,4]);
    c.setUint32(4,101,true); c.setUint32(8,300,true);
    c.setInt16(12,-150,true); c.setInt16(14,250,true); c.setUint32(16,108000,true);
    tel.set([0x37,0x48,1,3]);
    [101,302,0,1,4321,-4321,16263,16263,151000,226000,9000,9000].forEach((n,i)=>r.setInt32(4*i+4,n,true));
    const vectors=[];
    for (const frame of [cmd,tel]) {
        const n=frame.length;
        const sum=crc(frame.slice(0,n-2));
        new DataView(frame.buffer).setUint16(n-2,sum,true);
        const valid = array => crc(array.slice(0,n-2))===array[n-2]+256*array[n-1];
        check(valid(frame));
        for(let bit=0;bit<n*8;++bit){
            const corrupt=frame.slice();
            corrupt[bit>>3]^=1<<(bit%8);
            check(!valid(corrupt));
        }
        vectors.push({bytes:n,hex:[...frame].map(v=>v.toString(16).padStart(2,"0")).join(""),single_bit_rejected:n*8});
    }
    return vectors;
}
if(typeof module!=="undefined" && require.main===module)console.log(JSON.stringify(run(),null,2));
