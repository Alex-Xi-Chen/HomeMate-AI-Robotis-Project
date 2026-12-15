function [M,b] = hm_dynamics(q,v,loadKg,p)
% M*qdd+b = joint torque (viscous losses handled by the drive).
% World-coordinate forward recursion with qdd=0 gives the bias acceleration.
% The first six rigid bodies include S4R, fasteners and the closed gripper.
q=q(:); v=v(:);
M=diag(p.rotor); b=zeros(6,1);
R=eye(3); W=zeros(3,6); V=W;
w=zeros(3,1); alpha=w; a=w;
for i=1:7
    if i<=6
        r=R*p.offset(:,i); z=R*p.axis(:,i);
        V=V-skew(r)*W; W(:,i)=z;
        a=a+skew(alpha)*r+skew(w)^2*r;
        alpha=alpha+skew(w)*z*v(i); w=w+z*v(i);
        K=skew(p.axis(:,i));
        R=R*(eye(3)+sin(q(i))*K+(1-cos(q(i)))*K^2);
        mass=p.mass(i); scale=1;
    else
        mass=loadKg; scale=mass/p.mass(7);
    end
    r=R*p.com(:,i); I=scale*R*p.I(:,:,i)*R';
    U=V-skew(r)*W;
    M=M+mass*(U'*U)+W'*I*W;
    acc=a+skew(alpha)*r+skew(w)^2*r;
    b=b+mass*U'*(acc+[0;0;p.g])+W'*(I*alpha+skew(w)*I*w);
end
end

function A=skew(x)
A=[0 -x(3) x(2); x(3) 0 -x(1); -x(2) x(1) 0];
end
