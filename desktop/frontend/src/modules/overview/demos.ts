/** Starting points in the laboratories. Only the settings that matter; the rest is as usual there. */
export const DEMOS: { lab: string; name: string; text: string; screen: object }[] = [
  {
    lab: "modulation", name: "A carrier with the wrong phase", text: "The whole 16-QAM pattern turns by 12 degrees, towards the borders between the symbols.",
    screen: { scheme: "16qam", ebn0_db: 22, phase_deg: 12 },
  },
  {
    lab: "modulation", name: "Sampling at the wrong moment", text: "The signal arrives a fifth of a symbol late, so every sample is too early. The eye is not fully open there, and each QPSK point spreads out.",
    screen: { scheme: "qpsk", ebn0_db: 30, timing_offset: 0.2 },
  },
  {
    lab: "channel", name: "An echo that cuts holes in the band", text: "The echo is almost as strong as the direct path, so some frequencies nearly cancel.",
    screen: { scheme: "qpsk", esn0_db: 30, channel: { paths: [{ delay_s: 0, power_db: 0, phase_deg: 0 }, { delay_s: 2e-6, power_db: -1, phase_deg: 180 }] } },
  },
  {
    lab: "receiver", name: "A receiver without its equaliser", text: "Same signal and channel as usual, but the echo stays in. The last picture no longer shows 16 clean points.",
    screen: { receiver: { equalizer: "none" } },
  },
];
