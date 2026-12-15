function [model,trace] = hm_build(folder,p,time,ref)
% Runnable six-axis Simulink model. The saved model defaults to 400 g and MPC.
model='HomeMateServo';
if bdIsLoaded(model)
    error('Close the open HomeMateServo model before rebuilding it.');
end
load_system('simulink'); new_system(model);
cleanup=onCleanup(@() close_system(model,0));
ws=get_param(model,'ModelWorkspace');
[state,xi,motor]=hm_initial(ref(1,:)',p);
assignin(ws,'cfg',p); assignin(ws,'source',[time ref]);
assignin(ws,'initialState',state); assignin(ws,'initialXi',xi);
assignin(ws,'initialMotor',motor);
set_param(model,'SolverType','Fixed-step','Solver','FixedStepDiscrete', ...
    'FixedStep',num2str(p.dt),'StopTime',num2str(time(end)), ...
    'ReturnWorkspaceOutputs','on','SaveTime','off','SaveOutput','off');
add_block('simulink/Sources/From Workspace',[model '/Trajectory'], ...
    'VariableName','source','SampleTime',num2str(p.dt),'Interpolate','on', ...
    'Position',[35 185 145 235]);
functions={'Position and speed','Current PI and RL','Six axis dynamics'};
for k=1:3
    x=215+(k-1)*275;
    add_block('simulink/User-Defined Functions/Level-2 MATLAB S-Function', ...
        [model '/' functions{k}],'FunctionName','hm_block','Parameters',sprintf('%d,cfg',k), ...
        'Position',[x 160 x+158 275],'BackgroundColor','lightBlue');
end
delay={'Speed integral','Motor memory','Joint state'};
initial={'initialXi','initialMotor','initialState'};
for k=1:3
    x=245+(k-1)*275;
    add_block('simulink/Discrete/Unit Delay',[model '/' delay{k}], ...
        'SampleTime',num2str(p.dt),'InitialCondition',initial{k}, ...
        'Position',[x 60 x+80 108],'Orientation','left','BackgroundColor','yellow');
end
connect(model,'Trajectory/1','Position and speed/1');
connect(model,'Trajectory/1','Six axis dynamics/3');
connect(model,'Position and speed/1','Current PI and RL/1');
connect(model,'Current PI and RL/1','Six axis dynamics/2');
connect(model,'Position and speed/2','Speed integral/1');
connect(model,'Speed integral/1','Position and speed/3');
connect(model,'Current PI and RL/2','Motor memory/1');
connect(model,'Motor memory/1','Current PI and RL/3');
connect(model,'Six axis dynamics/1','Joint state/1');
connect(model,'Joint state/1','Six axis dynamics/1');
connect(model,'Joint state/1','Position and speed/2');
connect(model,'Joint state/1','Current PI and RL/2');
names={'jointLog','torqueLog','electricalLog','speedLog','activeLog'};
ports={'Joint state/1','Current PI and RL/1','Current PI and RL/3', ...
       'Position and speed/3','Position and speed/4'};
for k=1:numel(names)
    x=170+160*(k-1);
    add_block('simulink/Sinks/To Workspace',[model '/' names{k}], ...
        'VariableName',names{k},'SaveFormat','Array','MaxDataPoints','inf', ...
        'Position',[x 385 x+120 420],'BackgroundColor','green');
    connect(model,ports{k},[names{k} '/1']);
end
set_param(model,'ZoomFactor','FitSystem');
save_system(model,fullfile(folder,[model '.slx']));
try
    open_system(model);
    print(['-s' model],'-dpng','-r144',fullfile(folder,'Simulink.png'));
catch err
    warning('Diagram export failed: %s',err.message);
end
% The nominal reference, initial state and electrical parameters are shared.
% Only the actual plant load and controller choice change across the sweep.
trace=zeros(numel(time),43,9);
for m=1:3
    for j=1:3
        p.actualLoad=p.payloads(m);
        p.method=j;
        assignin(ws,'cfg',p);
        out=sim(model,'ReturnWorkspaceOutputs','on');
        trace(:,:,(m-1)*3+j)=[out.jointLog out.torqueLog out.electricalLog ...
            out.speedLog out.activeLog];
    end
end
end

function connect(model,src,dst)
add_line(model,src,dst,'autorouting','on');
end
