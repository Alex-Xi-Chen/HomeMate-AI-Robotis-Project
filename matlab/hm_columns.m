function header = hm_columns(first,groups)
header=first;
for i=1:numel(groups)
    for j=1:6
        header=[header sprintf(',%s%d',groups{i},j)]; %#ok<AGROW>
    end
end
end
