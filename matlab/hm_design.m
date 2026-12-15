function p = hm_design(p)
% Joint position error dynamics in acceleration coordinates (zero-order hold).
h=p.dt; A=[1 h;0 1]; B=[h*h/2;h];
p.positionP=9; p.speedP=23; p.speedI=38;
p.maxAcc=1.6;
Q=diag([300^2,16^2]); R=1;
P=Q;
for it=1:5000
    K=(R+B'*P*B)\(B'*P*A);
    next=Q+A'*P*(A-B*K);
    if norm(next-P,'fro')<1e-11*norm(P,'fro'), break; end
    P=next;
end
assert(it<5000 && max(abs(eig(A-B*K)))<1);
p.K=K;
% MPC uses the same stage cost as LQR, with explicit future acceleration bounds.
N=24; F=zeros(2*N,2); G=zeros(2*N,N);
for i=1:N
    F(2*i-1:2*i,:)=A^i;
    for j=1:i
        G(2*i-1:2*i,j)=A^(i-j)*B;
    end
end
W=kron(eye(N),Q);
p.N=N; p.H=G'*W*G+R*eye(N); p.D=G'*W*F;
s=eig(p.H); p.step=1/max(s);
p.beta=(sqrt(max(s))-sqrt(min(s)))/(sqrt(max(s))+sqrt(min(s)));
p.unconstrained=p.H\p.D;
end
