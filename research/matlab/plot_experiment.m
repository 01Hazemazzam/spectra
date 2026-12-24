function record = plot_experiment(file)
%PLOT_EXPERIMENT  Read an experiment that SPECTRA exported as JSON and draw its error rates.
%   record = plot_experiment('Four-modulations-in-noise.json')
record = jsondecode(fileread(file));
if ~any(strcmp(record.kind, {'ber', 'link'}))
    error('This file holds a study of the kind "%s", which has no error rates.', record.kind);
end
figure('Name', record.name);
for k = 1:numel(record.cases)
    if iscell(record.cases)
        item = record.cases{k};
    else
        item = record.cases(k);
    end
    points = item.result.points;
    x = [points.ebn0_db];
    ber = [points.ber];
    rate = [ber.rate];
    bars = errorbar(x, rate, rate - [ber.low], [ber.high] - rate, 'o', 'DisplayName', item.label);
    hold on
    theory = [points.ber_theory];                  % empty when no theory applies
    if numel(theory) == numel(x)
        plot(x, theory, '--', 'Color', bars.Color, 'HandleVisibility', 'off');
    end
end
set(gca, 'YScale', 'log');
grid on
xlabel('Eb/N0 (dB)');
ylabel('Bit error rate');
title(record.name, 'Interpreter', 'none');
legend('Location', 'southwest');
end
