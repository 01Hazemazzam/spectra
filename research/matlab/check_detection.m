function failed = check_detection()
%CHECK_DETECTION  Energy detector with a chi-square threshold, and cell-averaging CFAR.
[c, t] = load_case('detection');
x = t.samples.I + 1i * t.samples.Q;
N = c.samples_per_block;
energy = sum(abs(reshape(x, N, [])).^2, 1).';

% The energy of N noise samples over its power is a gamma variable with shape N.
threshold = c.noise_power * gammaincinv(c.pfa, N, 'upper');
failed = compare('block energies', energy, t.energy.energy, 1e-12);
failed = failed + compare('threshold', threshold, c.threshold, 1e-10);

% Detection probability: the signal energy mixes gamma distributions with Poisson weights.
s = N * 10^(c.snr_db / 10);
k = 0:400;
weights = exp(-s + k * log(s) - gammaln(k + 1));
pd = sum(weights .* gammainc(threshold / c.noise_power, N + k, 'upper'));
failed = failed + compare('detection probability', pd, c.pd_theory, 1e-9);

% CFAR: mean of the cells on both sides, leaving out the guard cells.
R = 2 * c.cfar_train;
factor = R * (c.cfar_pfa^(-1/R) - 1);
P = t.cfar.power;
reach = c.cfar_guard + c.cfar_train;
limit = nan(size(P));
for k = reach+1 : numel(P)-reach
    cells = [P(k-reach : k-c.cfar_guard-1); P(k+c.cfar_guard+1 : k+reach)];
    limit(k) = factor * mean(cells);
end
tested = ~isnan(limit);
failed = failed + compare('CFAR factor', factor, c.cfar_factor, 1e-10);
failed = failed + compare('CFAR tested cells', double(tested), double(~isnan(t.cfar.threshold)), 0);
failed = failed + compare('CFAR threshold', limit(tested), t.cfar.threshold(tested), 1e-10);
failed = failed + compare('CFAR detections', find(P > limit), c.cfar_detections, 0);
end
