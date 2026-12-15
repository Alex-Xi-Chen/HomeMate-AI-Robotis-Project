function next = hm_plant(state,tau,ref,p)
% Coupled forward dynamics. Acceleration held for one outer-loop step.
q=state(1:6); v=state(7:12);
[M,b]=hm_dynamics(q,v,p.actualLoad,p);
a=M\(tau+ref(61:66)-b-p.visc.*v);
next=[q+p.dt*v+.5*p.dt^2*a;v+p.dt*a];
end
