function failed = check_equalizer()
%CHECK_EQUALIZER  Linear equalisers for a known channel: smallest error (MMSE) and zero forcing.
[c, t] = load_case('equalizer');
h = t.channel.I + 1i * t.channel.Q;
A = zeros(numel(h) + c.taps - 1, c.taps);          % A*g is the channel followed by g
for k = 1:c.taps
    A(k : k+numel(h)-1, k) = h;
end
failed = 0;
names = {'mmse', 'zf'};
for a = 1:2
    if a == 1
        loading = c.noise_power;
    else
        loading = 1e-10 * real(trace(A' * A)) / c.taps;
    end
    target = c.([names{a} '_delay']) + c.precursors + 1;
    wanted = zeros(size(A, 1), 1);
    wanted(target) = 1;
    g = (A' * A + loading * eye(c.taps)) \ (A' * wanted);
    total = A * g;
    g = g / total(target);                         % gain 1 for the wanted symbol
    total = total / total(target);
    rest = sum(abs(total).^2) - 1 + c.noise_power * sum(abs(g).^2);
    reference = t.equalizer.([names{a} '_I']) + 1i * t.equalizer.([names{a} '_Q']);
    failed = failed + compare([upper(names{a}) ' coefficients'], g, reference, 1e-7);
    failed = failed + compare([upper(names{a}) ' predicted SINR'], 1 / rest, c.([names{a} '_sinr']), 1e-7);
end
end
