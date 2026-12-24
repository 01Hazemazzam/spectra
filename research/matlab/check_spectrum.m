function failed = check_spectrum()
%CHECK_SPECTRUM  Welch estimate of a real signal: power spectrum and power spectral density.
[c, t] = load_case('spectrum');
x = t.signal.x;
L = c.segment;
hop = L * (1 - c.overlap);
w = 0.5 - 0.5 * cos(2 * pi * (0:L-1).' / L);       % periodic Hann window
count = floor((numel(x) - L) / hop) + 1;
total = zeros(c.nfft, 1);
for k = 0:count-1
    X = fft(x(k*hop + (1:L)) .* w, c.nfft);
    total = total + abs(X).^2;
end
one_sided = total(1:c.nfft/2 + 1) / count;
one_sided(2:end-1) = 2 * one_sided(2:end-1);       % all but 0 Hz and fs/2
f = (0:c.nfft/2).' * c.fs / c.nfft;

failed = compare('number of segments', count, c.averages, 0);
failed = failed + compare('frequency axis', f, t.spectrum.frequency, 1e-12);
failed = failed + compare('power spectrum', one_sided / sum(w)^2, t.spectrum.power, 1e-10);
failed = failed + compare('power spectral density', one_sided / (c.fs * sum(w.^2)), t.spectrum.psd, 1e-10);
failed = failed + compare('noise bandwidth', c.fs * sum(w.^2) / sum(w)^2, c.enbw_hz, 1e-12);
end
