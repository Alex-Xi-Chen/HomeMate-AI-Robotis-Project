function [q,ok,residual] = hm_ik(target,seed,p)
% Local damped least squares on SE(3), with projection and monotone backtracking.
q = min(p.hi,max(p.lo,seed(:)));
ok = false;
for k=1:120
    [T,J]=hm_fk(q,p);
    e=error6(target,T);
    residual=[norm(e(1:3)), norm(e(4:6))/.34];
    if max(residual)<1e-7
        ok=true;
        return
    end
    J(4:6,:)=.34*J(4:6,:);
    lambda=.0003 + .02*min(1,norm(e));
    dq=J'*((J*J'+lambda^2*eye(6))\e);
    dq=dq/max(1,norm(dq,inf)/.35);
    for i=0:12
        trial=min(p.hi,max(p.lo,q+dq*2^(-i)));
        if norm(error6(target,hm_fk(trial,p)))<norm(e)
            break
        end
    end
    if norm(error6(target,hm_fk(trial,p)))>=norm(e) || k==120, return; end
    q=trial;
end
end

function e=error6(A,T)
R=A(1:3,1:3)*T(1:3,1:3)';
v=[R(3,2)-R(2,3);R(1,3)-R(3,1);R(2,1)-R(1,2)]/2;
a=atan2(norm(v),(trace(R)-1)/2);
if pi-a < 1e-7
    [V,D]=eig((R+R')/2); [~,i]=max(diag(D)); axis=V(:,i);
    if dot(axis,v)<0, axis=-axis; end
    w=a*axis;
else
    w=v*a/max(norm(v),eps);
end
e=[A(1:3,4)-T(1:3,4);.34*w];
end
