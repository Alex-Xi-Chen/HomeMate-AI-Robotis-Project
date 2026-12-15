function hm_pipe()
% GNU Octave adapter for the independent ROS 2 Jazzy + MuJoCo test.
% MATLAB's native ROS Toolbox route is hm_ros. Only this adapter uses pipes.
p=hm_design(hm_params()); p.method=3; p.actualLoad=.4;
[time,ref]=hm_reference(p);
[~,xi,motor]=hm_initial(ref(1,:)',p);
fprintf('ready %d\n',numel(time)-1); fflush(stdout);
for k=1:numel(time)-1
    line=input('','s'); assert(ischar(line));
    data=sscanf(line,'%f');
    assert(numel(data)==13 && data(1)==k && all(isfinite(data)));
    [u,xi]=hm_control(ref(k,:)',data(2:end),xi,p);
    [tau,motor]=hm_drive(u,data(2:end),motor,p);
    fprintf('%d %.17g %.17g %.17g %.17g %.17g %.17g\n',k,tau); fflush(stdout);
end
end
