function [command,xiNext,speedTarget,active] = hm_control(ref,state,xi,p)
% Same nominal inverse dynamics, sample period and limits for all controllers.
q=ref(1:6); v=ref(7:12); a=ref(13:18); b=ref(19:24);
M=reshape(ref(25:60),6,6);
ep=q-state(1:6); ev=v-state(7:12);
speedTarget=v; xiNext=xi; active=0;
if p.method==1
    % A P position loop followed by a PI speed loop (equivalent PID feedback).
    speedTarget=v+p.positionP*ep;
    dv=speedTarget-state(7:12);
    adjust=p.speedP*dv+p.speedI*xi;
elseif p.method==2
    adjust=p.K(1)*ep+p.K(2)*ev;
elseif p.method==3
    preview=reshape(ref(67:end),p.N,6);
    lower=-p.maxAcc-preview; upper=p.maxAcc-preview;
    x=[ep';ev'];
    U=p.unconstrained*x;
    if any(U(:)<lower(:) | U(:)>upper(:))
        % Strongly convex box QP. Stop on the projected gradient, not cost alone.
        y=U; g=p.D*x;
        for k=1:150
            next=max(lower,min(upper,y-p.step*(p.H*y-g)));
            y=next+p.beta*(next-U);
            U=next;
            if mod(k,5)==0
                r=U-max(lower,min(upper,U-p.step*(p.H*U-g)));
                if max(abs(r(:)))<1e-8, break; end
            end
        end
        assert(max(abs(r(:)))<1e-7,'MPC did not converge');
        active=1;
    end
    adjust=U(1,:)';
else
    error('Unknown controller');
end
raw=a+adjust;
acc=max(-p.maxAcc,min(p.maxAcc,raw));
command=b+M*acc+p.visc.*v;
if p.method==1
    free=(raw-acc).*dv<=0 & abs(command)<p.kt.*p.limitA;
    xiNext=xi+p.dt*dv.*free;
end
end
