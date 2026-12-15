function report = hm_ros(folder,p,ref,expected)
% Two ROS Toolbox DDS nodes, lockstep feedback, no hardware topics.
ctrl=ros2node('/hm_controller',72);
arm=ros2node('/hm_sim_arm',72);
cmd='/homemate/lab/torque'; sense='/homemate/lab/feedback';
kind='std_msgs/Float64MultiArray';
tx=ros2publisher(ctrl,cmd,kind); rx=ros2subscriber(arm,cmd,kind);
reply=ros2publisher(arm,sense,kind); read=ros2subscriber(ctrl,sense,kind);
pause(3);
[state,xi,motor]=hm_initial(ref(1,:)',p);
n=120; report=zeros(n,4);
for k=1:n
    goal=ref(k,:)';
    [u,xi]=hm_control(goal,state,xi,p);
    clock=tic;
    msg=ros2message(tx); msg.data=[k;u]; send(tx,msg);
    received=receive(rx,5); received=received.data(:);
    assert(numel(received)==7 && received(1)==k && all(isfinite(received)));
    [tau,motor]=hm_drive(received(2:end),state,motor,p);
    physical=hm_plant(state,tau,goal,p);
    msg=ros2message(reply); msg.data=[k;physical]; send(reply,msg);
    ack=receive(read,5); data=ack.data(:);
    assert(numel(data)==13 && data(1)==k && all(isfinite(data)));
    state=data(2:end);
    report(k,:)=[k k*p.dt toc(clock)*1000 norm(state-expected(k+1,1:12)',inf)];
end
hm_csv(fullfile(folder,'ros2.csv'),'sequence,sim_s,roundtrip_ms,max_state_error',report);
assert(max(report(:,4))<1e-7);
end
