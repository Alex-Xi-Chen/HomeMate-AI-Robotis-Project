function [tau,next,signal] = hm_drive(command,state,motor,p)
% Averaged q-axis current loop, exact RL hold at fixed velocity per substep.
h=p.dt/p.inner; v=state(7:12);
desired=max(-p.limitA,min(p.limitA,command./p.kt));
i=motor(1:6); integral=motor(7:12);
rise=1-exp(-p.R*h./p.L); emf=p.ke.*v; sumI=zeros(6,1);
for k=1:p.inner
    e=desired-i;
    raw=p.L*p.bandwidth.*e+integral+emf;
    volts=max(-p.bus,min(p.bus,raw));
    integral=integral+h*p.R*p.bandwidth.*e.*((raw-volts).*e<=0);
    i=i+rise.*((volts-emf)./p.R-i);
    sumI=sumI+i;
end
tau=p.kt.*(sumI/p.inner);
next=[i;integral]; signal=[desired;i;volts];
end
