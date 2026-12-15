function p = hm_params()
% All computations use SI, radians, column vectors and a floor-fixed base.
root = fullfile(fileparts(mfilename('fullpath')),'parameters');
a = dlmread(fullfile(root,'drives.csv'),',',1,0);
b = dlmread(fullfile(root,'bodies.csv'),',',1,0);
p.poses = dlmread(fullfile(root,'poses.csv'),',',1,0);
p.offset = a(:,2:4)'; p.offset(3,1) = p.offset(3,1) + 0.070;
p.axis = a(:,5:7)'; p.lo = a(:,8); p.hi = a(:,9);
p.rotor = a(:,10); p.stall = a(:,11); p.peak = a(:,12);
p.ratedA = a(:,13); p.peakA = a(:,14);
p.mass = b(:,3); p.com = b(:,4:6)';
for j = 1:7
    p.I(:,:,j) = reshape(b(j,7:15),3,3)';
end
% Standard DH rows are [a alpha d theta_offset]. J4 translates along the forearm.
p.dh = [0 -pi/2 p.offset(3,1) 0; p.offset(1,3) 0 0 0; 0 pi/2 0 pi/2;
        0 -pi/2 p.offset(1,4) 0; 0 pi/2 0 -pi/2; 0 0 -.152 0];
p.g = 9.80665;
p.dt = .005; p.inner = 10;
p.controlLoad = .20;
p.payloads = [0 .16 .40];
p.methods = {'PID','LQR','MPC'};
% Output-referred DC equivalent, not measured phase parameters.
p.kt = p.stall ./ p.ratedA;
p.ke = p.kt;
p.limitA = min(p.peakA, p.peak ./ p.kt);
p.R = [1.1 .55 .55 1.2 1.2 1.8]';
p.L = [.004 .003 .003 .004 .004 .005]';
p.bus = 48; p.bandwidth = 800;
p.visc = [.08 .16 .12 .03 .03 .02]';
end
