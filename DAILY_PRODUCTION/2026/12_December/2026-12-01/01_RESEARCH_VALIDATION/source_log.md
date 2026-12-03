# Source log: 1 Dec 2026

## Morning (snapshot fetched 08:06 IST, backed up as market_snapshot_morning_0806.json)
- **ERROR found in the evening:** Brent "-7.33% to $88.44" (spoken as "Crude crashed 7.3 percent") was a futures-roll artifact, not a real move. Yahoo BZ=F switched from the expiring contract (Monday 30 Nov close 95.66) to the next contract (~88). The morning snapshot labelled the new contract's early 1 Dec trading as a "30 Nov" bar (open 88.0, low 87.89, the same as the evening snapshot's 1 Dec bar). Like-for-like, Brent **rose** on 1 Dec: HDFC Sky reports +1.36% to $91.67.
- The number check passed because the figure matched the snapshot. The snapshot itself was wrong. build_morning.py needs a roll check: flag any Brent move above 5% whose new bar opens far from the prior close.

## Closing + levels (snapshot fetched ~20:20 IST, no STALE warning, expected session 2026-12-01)
- Data: Nifty 25,893.25 (-257.30, -0.98%), H 26,077.15, L 25,864.35, open 26,032.95 (below Monday's close 26,150.55). Sensex 84,483.08 (-537.94, -0.63%). Bank Nifty 64,168.05 (-0.96%). Nifty IT -0.45%. All match HDFC Sky's close report exactly.
- Drivers: profit-booking after Monday's ~2% rally and caution before the RBI policy on Fri 4 Dec. Sources: HDFC Sky "Sensex Sheds 538 pts, Nifty Ends at 25,893 on Profit-Booking, Weak IT Stocks; RBI Policy in Focus" (1 Dec 2026, 4:53 PM) and Ventura Securities "Why Did the Stock Market Fall Today, December 1?" (1 Dec 2026). Both reports also cite weak Asian cues and weekly expiry (Ventura); not used.
- Disagreement: a search-engine summary said Nifty IT fell "about 1.7%". Our data and HDFC Sky both say -0.45% at close (-2.03% intraday). Data wins; IT is not mentioned in the video.
- Crude: not used in either video because of the roll problem above. US index values in the evening snapshot are live intraday values (US market open), not closes; not used.
- Movers are from our tracked heavyweights only (phrased "among the heavyweights"). The actual Nifty top losers per both sources were Bajaj Auto, Power Grid, Sun Pharma, Tech Mahindra and Grasim, which are not in our tracked list.
- Levels (all observed): Monday's high 26,150.55, today's high 26,077.15, 26,000 and 25,800 (round numbers), today's low 25,864.35, Monday's low 25,729.65.
- No owner notes in 00_INPUT today.
