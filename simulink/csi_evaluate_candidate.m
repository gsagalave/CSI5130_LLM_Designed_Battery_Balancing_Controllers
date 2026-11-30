function resultJson = csi_evaluate_candidate(gain, currentCap, stopTime, outputFile, controller, initialSoc)
% Evaluate a controller in the saved four-cell model.
if nargin < 5
    controller = 'candidate';
end
controller = validatestring(controller, {'candidate', 'rule', 'nnls'});
if nargin < 6
    initialSoc = [0.90 0.78 0.86 0.81];
    setInitialSoc = false;
else
    validateattributes(initialSoc, {'numeric'}, {'real', 'finite', 'vector', 'numel', 4, '>', 0, '<=', 1});
    initialSoc = reshape(initialSoc, 1, 4);
    setInitialSoc = true;
end
validateattributes(gain, {'numeric'}, {'real', 'finite', 'scalar', '>=', 1, '<=', 1000});
validateattributes(currentCap, {'numeric'}, {'real', 'finite', 'scalar', '>=', 0.1, '<=', 10});
validateattributes(stopTime, {'numeric'}, {'real', 'finite', 'scalar', '>', 0, '<=', 0.5});
assert(ischar(outputFile) || (isstring(outputFile) && isscalar(outputFile)), 'Output path must be text.');
outputFile = char(outputFile);
assert(~isempty(outputFile) && ~isfile(outputFile), 'Output file already exists or is empty.');
model = 'Battery_Balancing_CSI5130';
modelFile = fullfile(fileparts(mfilename('fullpath')), [model '.slx']);
if ~bdIsLoaded(model)
    open_system(modelFile);
end
assert(strcmp(get_param(model, 'FileName'), modelFile), 'A different model with the same name is loaded.');
assert(strcmp(get_param(model, 'Dirty'), 'off'), 'Save or discard model changes before evaluating.');
assert(strcmp(get_param(model, 'SimulationStatus'), 'stopped'), 'Model is not stopped.');

in = Simulink.SimulationInput(model);
if setInitialSoc
    cells = [1 7 8 9];
    for k = 1:numel(cells)
        path = Simulink.ID.getFullName(sprintf('%s:%d', model, cells(k)));
        capacity = str2double(get_param(path, 'AH'));
        assert(isfinite(capacity) && capacity > 0, 'Invalid battery capacity.');
        in = in.setBlockParameter(path, 'charge', num2str(capacity * initialSoc(k), '%.17g'));
    end
end
if strcmp(controller, 'candidate')
    in = in.setBlockParameter(Simulink.ID.getFullName([model ':106']), 'sw', '0');
else
    in = in.setBlockParameter(Simulink.ID.getFullName([model ':106']), 'sw', '1');
    if strcmp(controller, 'nnls')
        switchSetting = '1';
    else
        switchSetting = '0';
    end
    in = in.setBlockParameter(Simulink.ID.getFullName([model ':87']), 'sw', switchSetting);
end
in = in.setVariable('Controller_Gain', gain, 'Workspace', model);
in = in.setVariable('Controller_Current_Cap', currentCap, 'Workspace', model);
for sid = [83 86 94 98 100 104]
    in = in.setBlockParameter(Simulink.ID.getFullName(sprintf('%s:%d', model, sid)), 'Decimation', '100');
end
in = in.setModelParameter('StopTime', num2str(stopTime, '%.17g'), ...
    'Solver', 'ode23t', 'RelTol', '1e-4', 'AbsTol', '1e-5', 'MaxStep', '1e-4', ...
    'Refine', '4', 'MaskedZcDiagnostic', 'warning', ...
    'SaveTime', 'off', 'SaveOutput', 'off', 'SignalLogging', 'off');
timer = tic;
out = sim(in);
elapsedSeconds = toc(timer);
t = out.out_soc.Time;
soc = orient(out.out_soc.Data, numel(t));
assert(size(soc, 2) == 4 && abs(t(end) - stopTime) < 1e-10, 'Unexpected SOC output or stop time.');
valid = all(isfinite(soc) & soc > 0 & soc <= 1, 2);
first = find(valid, 1);
assert(~isempty(first) && all(valid(first:end)), 'Invalid SOC after initialization.');
assert(max(abs(soc(first, :) - initialSoc)) < 1e-6, 'Unexpected initial SOC.');
spread = max(soc, [], 2) - min(soc, [], 2);
crossing = find(valid & spread <= 0.01, 1);
lastOutside = find(valid & spread > 0.01, 1, 'last');
firstTime = NaN;
sustainedTime = NaN;
if ~isempty(crossing)
    firstTime = t(crossing);
    if isempty(lastOutside)
        sustainedTime = t(first);
    elseif lastOutside < numel(t)
        sustainedTime = t(lastOutside + 1);
    end
end
diagnostics = out.SimulationMetadata.ExecutionInfo.WarningDiagnostics;
warnings = cell(1, numel(diagnostics));
for k = 1:numel(diagnostics)
    warnings{k} = struct('identifier', diagnostics(k).Diagnostic.identifier, ...
        'message', diagnostics(k).Diagnostic.message, 'simulation_time', diagnostics(k).SimulationTime);
end
metrics = struct('gain_amps_per_soc', gain, 'max_current_amps', currentCap, ...
    'stop_time_s', stopTime, 'initial_soc', soc(first, :), 'final_soc', soc(end, :), ...
    'final_spread', spread(end), 'mean_soc_drop', mean(soc(first, :)) - mean(soc(end, :)), ...
    'balance_time_s', firstTime, ...
    'sustained_balance_time_s', sustainedTime, 'warning_count', numel(warnings), ...
    'warnings', {warnings}, 'elapsed_seconds', elapsedSeconds, ...
    'soc_logging', 'full resolution', 'other_logging_decimation', 100);
metrics.controller = controller;
save(outputFile, 'out', 'metrics', '-v7.3');
resultJson = jsonencode(metrics);
end

function data = orient(data, n)
data = squeeze(double(data));
if size(data, 1) ~= n && size(data, 2) == n
    data = data';
end
assert(size(data, 1) == n, 'Unexpected signal dimensions.');
end
