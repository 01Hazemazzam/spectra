function failed = check_filters()
%CHECK_FILTERS  Butterworth low-pass from its poles, and a windowed-sinc FIR low-pass.
[c, t] = load_case('filters');
z1 = exp(-2i * pi * t.response.frequency / c.fs);  % z^-1 on the unit circle

% Butterworth: bilinear transform of the analogue sections with the cutoff pre-warped.
K = tan(pi * c.cutoff / c.fs);
y = t.signal.x;
H = ones(size(z1));
for k = 1:c.butterworth_order/2
    damping = 2 * sin(pi * (2*k - 1) / (2 * c.butterworth_order));
    a0 = 1 + damping * K + K^2;
    b = K^2 / a0 * [1 2 1];
    a = [1, 2 * (K^2 - 1) / a0, (1 - damping * K + K^2) / a0];
    y = filter(b, a, y);
    H = H .* (b(1) + b(2) * z1 + b(3) * z1.^2) ./ (a(1) + a(2) * z1 + a(3) * z1.^2);
end
failed = compare('Butterworth response', H, ...
                 t.response.butterworth_I + 1i * t.response.butterworth_Q, 1e-9);
failed = failed + compare('Butterworth output', y, t.signal.butterworth, 1e-9);

% FIR: ideal low-pass times a symmetric Hamming window, gain 1 at 0 Hz.
N = c.fir_taps;
m = (0:N-1).' - (N - 1) / 2;
x = 2 * c.cutoff / c.fs * m;
h = ones(N, 1);
h(x ~= 0) = sin(pi * x(x ~= 0)) ./ (pi * x(x ~= 0));
h = h .* (0.54 - 0.46 * cos(2 * pi * (0:N-1).' / (N - 1)));
h = h / sum(h);
G = zeros(size(z1));
for k = N:-1:1
    G = G .* z1 + h(k);
end
failed = failed + compare('FIR coefficients', h, t.fir.h, 1e-12);
failed = failed + compare('FIR response', G, t.response.fir_I + 1i * t.response.fir_Q, 1e-10);
failed = failed + compare('FIR output', filter(h, 1, t.signal.x), t.signal.fir, 1e-10);
end
