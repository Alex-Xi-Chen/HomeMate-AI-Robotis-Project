function [time,ref] = hm_reference(p)
% Three continuous quintic segments. Endpoints have zero speed and acceleration.
way=[p.poses(1:2,2:7); .65 -1.15 1.45 .60 -.50 -.70; .23 -.47 .68 -.25 -.21 .35];
duration=3.6; ticks=round(duration/p.dt);
time=(0:(size(way,1)-1)*ticks)'*p.dt;
n=numel(time); ref=zeros(n,66+6*p.N);
for k=1:n
    j=min(size(way,1)-1,1+floor((k-1)/ticks));
    u=(k-1-(j-1)*ticks)/ticks;
    d=way(j+1,:)-way(j,:);
    q=way(j,:)+d*(10*u^3-15*u^4+6*u^5);
    v=d*(30*u^2-60*u^3+30*u^4)/duration;
    a=d*(60*u-180*u^2+120*u^3)/duration^2;
    [M,b]=hm_dynamics(q,v,p.controlLoad,p);
    ref(k,1:60)=[q v a b' M(:)'];
    if time(k)>=4.45 && time(k)<4.70
        ref(k,62)=-5.5; % unannounced J2 disturbance (Nm)
    end
end
for k=1:n
    future=ref(min(n,k:k+p.N-1),13:18);
    ref(k,67:end)=future(:)';
end
assert(all(all(ref(:,1:6)>=p.lo' & ref(:,1:6)<=p.hi')));
end
