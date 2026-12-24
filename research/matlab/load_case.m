function [config, tables] = load_case(name)
%LOAD_CASE  Parameters and tables of one folder in research/reference_data.
%   tables.<file>.<column> is a column vector.
folder = fullfile(fileparts(mfilename('fullpath')), '..', 'reference_data', name);
config = jsondecode(fileread(fullfile(folder, 'config.json')));
files = dir(fullfile(folder, '*.csv'));
tables = struct();
for k = 1:numel(files)
    [~, file] = fileparts(files(k).name);
    path = fullfile(folder, files(k).name);
    id = fopen(path, 'r');
    header = strsplit(strtrim(fgetl(id)), ',');
    fclose(id);
    values = readmatrix(path, 'NumHeaderLines', 1);
    for c = 1:numel(header)
        tables.(file).(matlab.lang.makeValidName(header{c})) = values(:, c);
    end
end
end
