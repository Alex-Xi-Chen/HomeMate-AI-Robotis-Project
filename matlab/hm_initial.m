function [state,xi,motor] = hm_initial(ref,p)
state=ref(1:12); xi=zeros(6,1);
i=ref(19:24)./p.kt;
motor=[i;p.R.*i];
end
