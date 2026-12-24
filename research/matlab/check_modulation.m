function failed = check_modulation()
%CHECK_MODULATION  16-QAM mapping and decisions, root raised cosine pulse, exact error rates.
[c, t] = load_case('modulation');

% Map: first two bits on I, last two on Q, Gray code, highest level first, mean energy 1.
bits = reshape(t.bits.sent, 4, []).';
scale = 1 / sqrt(10);
symbols = scale * (axis_level(bits(:, 1), bits(:, 2)) + 1i * axis_level(bits(:, 3), bits(:, 4)));
failed = compare('16-QAM symbols', symbols, t.symbols.sent_I + 1i * t.symbols.sent_Q, 1e-14);

% Decide: nearest level on each axis.
r = (t.symbols.received_I + 1i * t.symbols.received_Q) / scale;
[b1, b2] = axis_bits(real(r));
[b3, b4] = axis_bits(imag(r));
decided = reshape([b1 b2 b3 b4].', [], 1);
failed = failed + compare('decided bits', decided, t.bits.decided, 0);
failed = failed + compare('bit errors', sum(decided ~= t.bits.sent), c.bit_errors, 0);

% Pulse with energy 1.
beta = c.rolloff;
x = (-c.span_symbols/2 : 1/c.samples_per_symbol : c.span_symbols/2).';
h = zeros(size(x));
for k = 1:numel(x)
    if abs(x(k)) < 1e-9
        h(k) = 1 - beta + 4 * beta / pi;
    elseif abs(abs(4 * beta * x(k)) - 1) < 1e-9
        a = pi / (4 * beta);
        h(k) = beta / sqrt(2) * ((1 + 2/pi) * sin(a) + (1 - 2/pi) * cos(a));
    else
        h(k) = (sin(pi * x(k) * (1 - beta)) + 4 * beta * x(k) * cos(pi * x(k) * (1 + beta))) ...
               / (pi * x(k) * (1 - (4 * beta * x(k))^2));
    end
end
failed = failed + compare('root raised cosine', h / sqrt(sum(h.^2)), t.pulse.h, 1e-12);

% Error rates in white noise.
g = 10.^(t.theory.ebn0_db / 10);
Q = @(x) 0.5 * erfc(x / sqrt(2));
bpsk = Q(sqrt(2 * g));
a = sqrt(4 * g / 5);
qam16 = (3 * Q(a) + 2 * Q(3 * a) - Q(5 * a)) / 4;
b = sqrt(2 * g / 7);
qam64 = (7 * Q(b) + 6 * Q(3*b) - Q(5*b) + Q(9*b) - Q(13*b)) / 12;
names = fieldnames(t.theory);                      % MATLAB renames columns that start with a digit
failed = failed + compare('BER of BPSK', bpsk, t.theory.bpsk, 1e-12);
failed = failed + compare('BER of QPSK', bpsk, t.theory.qpsk, 1e-12);
failed = failed + compare('BER of 16-QAM', qam16, t.theory.(names{4}), 1e-12);
failed = failed + compare('BER of 64-QAM', qam64, t.theory.(names{5}), 1e-12);
failed = failed + compare('BER of 2-FSK, non-coherent', 0.5 * exp(-g / 2), t.theory.(names{6}), 1e-12);
end

function level = axis_level(first, second)
% 00, 01, 11, 10 are the levels 3, 1, -1, -3.
level = (1 - 2 * first) .* (3 - 2 * second);
end

function [first, second] = axis_bits(x)
first = double(x < 0);
second = double(abs(x) < 2);
end
