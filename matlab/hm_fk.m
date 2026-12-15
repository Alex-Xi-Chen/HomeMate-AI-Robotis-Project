function [T,J,O] = hm_fk(q,p)
% Standard DH forward transform and geometric Jacobian at the tool centre.
q = q(:); T = eye(4); O = zeros(3,7); Z = zeros(3,6);
for j=1:6
    Z(:,j) = T(1:3,3); O(:,j) = T(1:3,4);
    row = p.dh(j,:); t = q(j) + row(4);
    c=cos(t); s=sin(t); u=cos(row(2)); w=sin(row(2));
    T = T * [c -s*u s*w row(1)*c; s c*u -c*w row(1)*s;
             0 w u row(3); 0 0 0 1];
end
O(:,7)=T(1:3,4);
if nargout>1
    J=[cross(Z,O(:,7)-O(:,1:6),1); Z];
end
end
