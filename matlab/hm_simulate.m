function trace = hm_simulate(ref,p)
% Columns: measured q,v, mean torque, desired and final current, voltage,
% speed reference, MPC constrained horizon flag. Values follow the same sample.
n=size(ref,1); trace=zeros(n,43);
[state,xi,motor]=hm_initial(ref(1,:)',p);
for k=1:n
    goal=ref(k,:)';
    [command,xi,speed,active]=hm_control(goal,state,xi,p);
    [tau,motor,signals]=hm_drive(command,state,motor,p);
    trace(k,:)=[state;tau;signals;speed;active]';
    state=hm_plant(state,tau,goal,p);
end
assert(all(isfinite(trace(:))) && all(all(trace(:,1:6)>=p.lo'-1e-7 & trace(:,1:6)<=p.hi'+1e-7)));
end
