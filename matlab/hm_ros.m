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
n=size(expected,1)-1; report=zeros(n,4);
for k=1:n
    goal=ref(k,:)';
    [u,xi]=hm_control(goal,state,xi,p);
    clock=tic;
    received=transfer(tx,rx,[k;u]);
    assert(numel(received)==7 && received(1)==k && all(isfinite(received)));
    [tau,motor]=hm_drive(received(2:end),state,motor,p);
    physical=hm_plant(state,tau,goal,p);
    data=transfer(reply,read,[k;physical]);
    assert(numel(data)==13 && data(1)==k && all(isfinite(data)));
    state=data(2:end);
    report(k,:)=[k k*p.dt toc(clock)*1000 norm(state-expected(k+1,1:12)',inf)];
end
hm_csv(fullfile(folder,'ros2.csv'),'sequence,sim_s,roundtrip_ms,max_state_error',report);
assert(max(report(:,4))<1e-7);
end

function data = transfer(pub,sub,values)
% receive() can miss a packet delivered before it starts waiting. Keep
% one outstanding sequence and look up the last packet, even on loopback.
msg=ros2message(pub); msg.data=values;
sent=tic;
send(pub,msg);
while toc(sent)<10
    latest=sub.LatestMessage;
    if ~isempty(latest) && ~isempty(latest.data)
        data=latest.data(:);
        if data(1)==values(1)
            assert(isequal(values,data));
            return
        end
        assert(data(1)==values(1)-1,'Unexpected sequence');
    end
    pause(.001);
end
error('No ROS 2 reply on %s for sequence %d',sub.TopicName,values(1));
end
