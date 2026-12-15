% Run from the extracted kit or the full HomeMate repository (R2025b).
here = fileparts(mfilename('fullpath'));
src = fullfile(here,'matlab');
if ~isfolder(src), src = fullfile(here,'..','..','matlab'); end
addpath(src);
model = fullfile(here,'HomeMateServo.slx');
assert(~bdIsLoaded('HomeMateServo'),'Close the open HomeMateServo model before starting the demo.');
load_system(model);
result = sim('HomeMateServo','ReturnWorkspaceOutputs','on');
values = [result.jointLog result.torqueLog result.electricalLog result.speedLog result.activeLog];
assert(isequal(size(values),[2161 43]) && all(isfinite(values),'all'));
if isfile(fullfile(here,'MPC_3.csv'))
    saved = readmatrix(fullfile(here,'MPC_3.csv'),'NumHeaderLines',1);
else
    params = get_param('HomeMateServo','ModelWorkspace');
    sample = getVariable(params,'source');
    saved = [sample(:,1) hm_simulate(sample(:,2:end),getVariable(params,'cfg'))];
end
difference = max(abs(values-saved(:,2:44)),[],'all');
assert(difference<1e-6,'Simulation does not match the published MPC trace.');
fprintf('HomeMate 400 g MPC: 2161 samples x 43 channels, max difference %.5g\n',difference);
if usejava('desktop')
    open_system('HomeMateServo');
    figure('Name','HomeMate S4R');
    tiledlayout(2,1);
    nexttile;
    plot(saved(:,1),rad2deg(values(:,1:6)));
    grid on; ylabel('Angle (deg)'); legend('J1','J2','J3','J4','J5','J6');
    nexttile;
    plot(saved(:,1),values(:,13:18));
    grid on; xlabel('Time (s)'); ylabel('Torque (N m)');
else
    close_system('HomeMateServo',0);
end
