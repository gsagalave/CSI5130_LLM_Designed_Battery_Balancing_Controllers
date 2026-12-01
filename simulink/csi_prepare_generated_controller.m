function csi_prepare_generated_controller(modelFile, scriptFile)
% Install locally rendered controller code into a copied model.
modelFile = char(modelFile);
scriptFile = char(scriptFile);
originalFile = fullfile(fileparts(mfilename('fullpath')), 'Battery_Balancing_CSI5130.slx');
assert(~strcmpi(modelFile, originalFile), 'The original model must not be modified.');
assert(isfile(modelFile) && isfile(scriptFile), 'Model copy and controller script must exist.');
model = 'Battery_Balancing_CSI5130';
assert(~bdIsLoaded(model), 'A model with the same name is already loaded.');
open_system(modelFile);
assert(strcmp(get_param(model, 'FileName'), modelFile), 'Unexpected model file.');
chartPath = Simulink.ID.getFullName([model ':107']);
open_system(chartPath);
root = sfroot;
chart = root.find('-isa', 'Stateflow.EMChart', 'Path', chartPath);
assert(numel(chart) == 1, 'Expected exactly one MATLAB Function3 chart.');
chart.Script = fileread(scriptFile);
save_system(model, modelFile);
end
