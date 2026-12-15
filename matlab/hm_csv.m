function hm_csv(file,header,values)
assert(size(values,2)==numel(strsplit(header,',')) && all(isfinite(values(:))));
fid=fopen(file,'w');
assert(fid>0,'Cannot write results');
guard=onCleanup(@() fclose(fid));
fprintf(fid,'%s\n',header);
fmt=[repmat('%.12g,',1,size(values,2)-1) '%.12g\n'];
fprintf(fid,fmt,values');
end
