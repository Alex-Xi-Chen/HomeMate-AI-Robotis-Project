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
    delta=zeros(43*9,4);
    for k=1:9
        id=mod(k-1,3)+1;
        kg=p.payloads(ceil(k/3));
        err=max(abs(result(:,:,k)-expected(:,:,k)),[],1);
        delta((k-1)*43+(1:43),:)=[repmat([id kg],43,1) (1:43)' err'];
    end
    hm_csv(fullfile(folder,'simulink.csv'),'method,kg,channel,max_abs_error',delta);
    assert(max(delta(:,4))<1e-6,'Simulink and time-step implementation differ');
    fprintf('Simulink: 9 runs, %d samples each, 43 channels, max delta %.5g\n',numel(t),max(delta(:,4)));
catch e
    disp(getReport(e,'extended')); failures{end+1}='Simulink';
end
try
    r=hm_ros(folder,p,ref,expected(:,:,end));
    fprintf('ROS 2: %d exchanges, max state mismatch %.5g\n',size(r,1),max(r(:,4)));
catch e
    disp(getReport(e,'extended')); failures{end+1}='ROS 2';
end
assert(isempty(failures),['Incomplete validation: ' strjoin(failures,', ')]);
end
