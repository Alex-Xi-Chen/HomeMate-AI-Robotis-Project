function result=hm_checks(p,folder)
% Compare two independent descriptions: standard DH and physical CAD joint axes.
result=zeros(4,7);
for k=1:4
    d=p.poses(k,:); q=d(2:7)';
    target=[reshape(d(11:19),3,3)' d(8:10)'; 0 0 0 1];
    [T,J]=hm_fk(q,p);
    [~,ok,r]=hm_ik(target,q+.03*[1;-1;1;1;-1;1],p);
    assert(ok);
    [M,b]=hm_dynamics(q,zeros(6,1),.4,p);
    assert(min(eig(M))>0);
    required=1.1*(abs(b)+diag(M));
    result(k,:)=[k norm(T-target,'fro') r norm(abs(b)-d(20:25)',inf) ...
                 norm(required-d(26:31)',inf) required(2)];
    h=1e-6;
    for j=1:6
        e=zeros(6,1); e(j)=h;
        D=(hm_fk(q+e,p)-hm_fk(q-e,p))/(2*h);
        S=D(1:3,1:3)*T(1:3,1:3)';
        assert(norm(J(:,j)-[D(1:3,4);S(3,2);S(1,3);S(2,1)])<1e-8);
    end
end
assert(max(max(result(:,2:6)))<1e-7);
bad=eye(4); bad(1,4)=2;
[~,ok]=hm_ik(bad,zeros(6,1),p); assert(~ok);
% For a rigid body system v' C(q,v)v = 1/2 v' Mdot v.
v=[.21;-.22;.12;.17;-.19;.15];
[~,f]=hm_dynamics(q,v,.4,p);
D=(hm_dynamics(q+h*v,v,.4,p)-hm_dynamics(q-h*v,v,.4,p))/(2*h);
assert(abs(v'*(f-b)-.5*v'*D*v)<1e-7);
hm_csv(fullfile(folder,'checks.csv'),'pose,fk_fro,ik_m,ik_rad,gravity_Nm,drive_Nm,J2_need_Nm',result);
end
