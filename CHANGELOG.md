# Weeablo changelog

## 0.1.5 (2026-12-03)

- Placing items or merging gold in Griswold’s shared storage now plays the PlayStation inventory’s item-specific placement sounds (including deposits, withdrawals, gold merges, and returning a lifted item to its original cell). Pickup, rejection, card retry and silent Cross cancellation stay unchanged.

## 0.1.4 (2026-11-30)

- Griswold’s shared storage now opens after restarting the emulator and restoring a state made on this build. Circle retries the card and shows **Card ready** or **Retry failed**.
- Existing character, world and stash files carry over. Load a native save when switching disc versions, then make a fresh emulator state.

## 0.1.3 (2026-11-28)

- English button prompts across menus, spellbook, inventory, quests, books and credits now match Japanese PlayStation controls (Circle for select/continue, Cross for back, Triangle to read/use/view).
- The Perks menu now uses `*` for the active row instead of a stray Triangle glyph, and Griswold’s shared storage hides the “Press [Triangle] to use/read/view” prompt while keeping item descriptions intact.

## 0.1.2 (2026-11-28)

- Griswold’s storage now matches the PlayStation inventory’s item-lift visuals. Picked-up items float offset with a translucent drop shadow above the grid and underlying items, clear their source cells while held, and use the vanilla held and blocked cell highlights (including checking the 8,000-gold pile cap before showing a merge highlight).

## 0.1.1 (2026-11-28)

- Griswold’s storage now aligns with the backpack. Triangle switches grids while browsing or carrying an item. An empty stash and an unreadable card have distinct messages.
- Supported Japanese cards with overlapping character and world entries can use storage. New saves preserve the ten original blocks. The game checks the original checksum before loading the older world from its two intact blocks.

## 0.1.0 (2026-11-28)

The first standalone package brings the existing personal build to the original Japanese disc. These changes accumulated over several earlier builds.

- **Language and controls.** English menus, items and dialogue accompany the Japanese voices. Leaving town dialogue restores the game view. On the default Japanese layout, L1 uses mana and R1 uses health. Saved custom bindings take precedence.
- **Characters.** Spend up to twelve perk points across class abilities, shared perks and a level-24 ultimate. New games offer the original random quest selection or a fixed quest set.
- **Items.** Nineteen additional unique rings and amulets have their own inventory sprites. Gold stacks hold 8,000, up from 5,000. Character import preserves quest uniques and matching co-op equipment.
- **Dungeon.** Level 16 brings Blood Knights back alongside Advocates and Diablo, with repacked PlayStation graphics and knight sounds.
- **Town and saves.** Griswold offers a shared 10 × 4 storage grid for heroes on the same card. Supported earlier character saves import with their items and gold. Back up the whole card before migrating.
- **Installation.** One cumulative patch reconstructs the verified game from SLPS-01416. The installer checks the original disc, patch and finished BIN with SHA-256.
