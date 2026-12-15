function hm_native(folder)
% Complete native run. No Coder or controller toolbox required.
if nargin==0, folder=fullfile('runs','matlab'); end
if ~exist(folder,'dir'), mkdir(folder); end
[~,attrs]=fileattrib(folder); folder=attrs.Name;
diary(fullfile(folder,'native.log'));
cleanup=onCleanup(@() diary('off'));
disp(version); disp(ver('simulink')); disp(ver('ros'));
[p,t,ref,expected]=hm_study(folder);
hm_matched(folder);
failures={};
try
    [~,result]=hm_build(folder,p,t,ref);
    assert(isequal(size(result),size(expected)));
    delta=max(abs(result-expected),[],1);
    hm_csv(fullfile(folder,'simulink.csv'),'channel,max_abs_error',[(1:43)' delta']);
    assert(max(delta)<1e-6,'Simulink and time-step implementation differ');
    fprintf('Simulink: %d samples, 43 channels, max delta %.5g\n',numel(t),max(delta));
catch e
    disp(getReport(e,'extended')); failures{end+1}='Simulink';
end
try
    r=hm_ros(folder,p,ref,expected);
    fprintf('ROS 2: %d exchanges, max state mismatch %.5g\n',size(r,1),max(r(:,4)));
catch e
    disp(getReport(e,'extended')); failures{end+1}='ROS 2';
end
assert(isempty(failures),['Incomplete validation: ' strjoin(failures,', ')]);
end
