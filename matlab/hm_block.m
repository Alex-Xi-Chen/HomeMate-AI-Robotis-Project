function hm_block(block)
% Stateless Level-2 block. All memory (including PI terms) is visible in the model.
block.NumDialogPrms=2;
mode=block.DialogPrm(1).Data;
p=block.DialogPrm(2).Data;
switch mode
    case 1
        in=[66+6*p.N 12 6]; out=[6 6 6 1];
    case 2
        in=[6 12 12]; out=[6 12 18];
    case 3
        in=[12 6 66+6*p.N]; out=12;
end
block.NumInputPorts=numel(in);
block.NumOutputPorts=numel(out);
for j=1:numel(in)
    block.InputPort(j).Dimensions=in(j);
    block.InputPort(j).DatatypeID=0;
    block.InputPort(j).Complexity='Real';
    block.InputPort(j).DirectFeedthrough=true;
end
for j=1:numel(out)
    block.OutputPort(j).Dimensions=out(j);
    block.OutputPort(j).DatatypeID=0;
    block.OutputPort(j).Complexity='Real';
end
block.SampleTimes=[p.dt 0];
block.SimStateCompliance='DefaultSimState';
block.RegBlockMethod('Outputs',@outputs);
end

function outputs(block)
p=block.DialogPrm(2).Data;
a=block.InputPort(1).Data(:); b=block.InputPort(2).Data(:); c=block.InputPort(3).Data(:);
switch block.DialogPrm(1).Data
    case 1
        [x,y,z,w]=hm_control(a,b,c,p);
        block.OutputPort(1).Data=x; block.OutputPort(2).Data=y;
        block.OutputPort(3).Data=z; block.OutputPort(4).Data=w;
    case 2
        [x,y,z]=hm_drive(a,b,c,p);
        block.OutputPort(1).Data=x; block.OutputPort(2).Data=y;
        block.OutputPort(3).Data=z;
    case 3
        block.OutputPort(1).Data=hm_plant(a,b,c,p);
end
end
