function hm_matched(folder)
% Paired experiment. Change the controller model only, keep the physical load.
if ~exist(folder,'dir'), mkdir(folder); end
p=hm_design(hm_params());
rows=zeros(9,7);
for m=1:3
    p.actualLoad=p.payloads(m);
    p.controlLoad=p.actualLoad;
    [t,ref]=hm_reference(p);
    errors=zeros(numel(t),3);
    for j=1:3
        p.method=j;
        trace=hm_simulate(ref,p);
        err=zeros(numel(t),1);
        for k=1:numel(t)
            A=hm_fk(ref(k,1:6),p); B=hm_fk(trace(k,1:6),p);
            err(k)=1000*norm(A(1:3,4)-B(1:3,4));
        end
        errors(:,j)=err;
        rows((m-1)*3+j,:)=[j p.actualLoad sqrt(mean(err.^2)) max(err) ...
            max(abs(trace(:,4)-ref(:,4)))*180/pi sum(trace(:,43)) max(err(t<4.45))];
    end
    hm_csv(fullfile(folder,sprintf('matched_errors_%d.csv',m)), ...
        'time_s,PID_mm,LQR_mm,MPC_mm',[t errors]);
end
hm_csv(fullfile(folder,'matched.csv'), ...
    'method,kg,tcp_rms_mm,tcp_peak_mm,roll_peak_deg,mpc_active_steps,before_disturbance_mm',rows);
end
