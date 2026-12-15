function [p,time,ref,traces] = hm_study(folder)
% Run the same numerical study in MATLAB or GNU Octave. SI unless labelled.
if nargin==0, folder=fullfile('runs','matlab'); end
if ~exist(folder,'dir'), mkdir(folder); end
p=hm_design(hm_params());
hm_checks(p,folder);
hm_workspace(p,folder);
[time,ref]=hm_reference(p);
n=numel(time); xyz=zeros(n,3);
for k=1:n
    T=hm_fk(ref(k,1:6),p); xyz(k,:)=T(1:3,4)';
end
traces=zeros(n,43,9); metrics=zeros(9,11); row=0;
for m=1:numel(p.payloads)
    p.actualLoad=p.payloads(m);
    torque=zeros(n,6);
    for k=1:n
        [M,b]=hm_dynamics(ref(k,1:6),ref(k,7:12),p.actualLoad,p);
        torque(k,:)=(M*ref(k,13:18)'+b+p.visc.*ref(k,7:12)')';
    end
    hm_csv(fullfile(folder,sprintf('inverse_%d.csv',m)), ...
           hm_columns('time_s',{'q','v','a','tau'}),[time ref(:,1:18) torque]);
    for method=1:3
        p.method=method; last=hm_simulate(ref,p); diffQ=ref(:,1:6)-last(:,1:6);
        actual=zeros(n,3);
        for k=1:n
            T=hm_fk(last(k,1:6),p); actual(k,:)=T(1:3,4)';
        end
        err=1000*sqrt(sum((actual-xyz).^2,2));
        header=hm_columns('time_s',{'q','v','tau','iref','amps','volts','vref'});
        hm_csv(fullfile(folder,sprintf('%s_%d.csv',p.methods{method},m)), ...
               [header ',mpc_active,x,y,z,err_mm'],[time last actual err]);
        assert(max(max(abs(last(:,7:12))))<=1.6);
        copper=trapz(time,last(:,25:30).^2*p.R);
        row=row+1; traces(:,:,row)=last;
        metrics(row,:)=[method p.actualLoad sqrt(mean(err.^2)) max(err) ...
            sqrt(mean(diffQ(:).^2))*180/pi max(abs(last(:,14))) ...
            max(max(abs(last(:,25:30))./p.peakA')) copper sum(last(:,43)) ...
            max(err(time>=4.45 & time<=5.45)) max(max(abs(last(:,7:12))))];
        fprintf('%s %.2f kg  TCP RMS %.4f mm  peak %.4f mm\n',p.methods{method},p.actualLoad,metrics(row,3:4));
    end
end
hm_csv(fullfile(folder,'metrics.csv'),['method,kg,tcp_rms_mm,tcp_peak_mm,joint_rms_deg,' ...
    'J2_peak_Nm,peak_current_fraction,copper_J,mpc_active_steps,disturbance_peak_mm,speed_peak_rad_s'],metrics);
fid=fopen(fullfile(folder,'engine.txt'),'w');
if exist('OCTAVE_VERSION','builtin')
    fprintf(fid,'GNU Octave %s\n',version);
else
    fprintf(fid,'MATLAB %s\n',version);
end
fclose(fid);
end
