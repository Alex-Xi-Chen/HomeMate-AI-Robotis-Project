function hm_workspace(p,folder)
% Deterministic Halton samples. Position rows are scaled by a length of 0.66 m.
n=16384; samples=zeros(n,6); bases=[2 3 5 7 11 13];
for j=1:6
    b=bases(j); x=(1:n)'; f=1;
    while any(x)
        f=f/b; samples(:,j)=samples(:,j)+f*mod(x,b); x=floor(x/b);
    end
end
samples=p.lo'+samples.*(p.hi-p.lo)';
values=zeros(n,5);
for i=1:n
    values(i,:)=measure(samples(i,:),p);
end
hm_csv(fullfile(folder,'workspace.csv'),hm_columns('x,y,z,sigma_min,inv_cond',{'q'}),[values samples]);
w=linspace(-1.9,.2,601)'; w=sort([w;-pi/2]);
scan=zeros(numel(w),6);
for k=1:numel(w)
    q=p.poses(2,2:7); q(5)=w(k);
    scan(k,:)=[w(k) measure(q,p)];
end
assert(min(scan(:,5))<1e-12);
hm_csv(fullfile(folder,'singularity.csv'),'q5,x,y,z,sigma_min,inv_cond',scan);
end

function values=measure(q,p)
[T,J]=hm_fk(q,p);
J(1:3,:)=J(1:3,:)/.66;
s=svd(J);
values=[T(1:3,4)' s(end) s(end)/s(1)];
end
