# ABYSS CLIENT — Spotify Feature Scope

**Status:** Phase 1 concept decision; no Spotify code is implemented yet.  
**Target:** optional feature track for ABYSS CLIENT 2.0.

## 1. First prototype direction

Build the first Spotify prototype as a separate, optional controls panel inside ABYSS CLIENT. It should control the user's normal Spotify app / Spotify Connect device through Spotify's supported Web API. It is not a Subnautica 2 audio player and does not inject or mix Spotify audio into the game.

This is the initial low-risk direction for a prototype, not a claim that every proposed use has already been approved by Spotify. Re-check Spotify's current developer policy and app access requirements before implementation or release.

## 2. Prototype features to evaluate

- Connect and disconnect a Spotify account.
- Display basic currently-playing information when the API makes it available.
- Offer basic playback controls against the user's active Spotify device, if the user's account and Spotify device meet API requirements.
- Show clear states for no active device, unavailable account access, expired authorization, rate limiting, and API/network errors.
- Keep the feature disabled unless the user explicitly connects Spotify.

Not in the first prototype: Spotify audio streaming inside ABYSS or Subnautica 2, audio capture/extraction, a game overlay, synchronized lyrics/visualizers, or any attempt to bypass Spotify's player, account, or API requirements.

## 3. Authentication and privacy requirements

- Use Spotify's Authorization Code with PKCE flow for the desktop app; do not ship a private client secret in the EXE.
- Request only scopes that the prototype actually uses. Candidate scopes for evaluation are `user-read-currently-playing` and `user-modify-playback-state`.
- Validate the OAuth `state` value and use a fresh cryptographic PKCE verifier for each authorization.
- Store refresh/access tokens using an OS-protected credential store where practical; do not write tokens to logs or support reports.
- Provide a visible disconnect/revoke path and clear local credentials when the user disconnects.
- Do not make Spotify a required dependency for mod import, game detection, UE4SS, or normal ABYSS startup.

## 4. Account and device limitations

Spotify documents playback-control endpoints as Premium-only. Those operations act on the user's Spotify clients / active Connect device; they do not turn ABYSS into a music-streaming player. The UI must report this limitation clearly instead of presenting failed controls as an ABYSS error.

At least one compatible Spotify playback device must be available to control. The prototype should not start or proxy audio itself.

## 5. Technical gates before implementation

1. Re-read Spotify's developer policy and API access/eligibility rules immediately before coding.
2. Confirm that the proposed ABYSS companion controls use is accepted for the application and intended distribution.
3. Verify currently available API endpoints, scopes, Premium requirements, rate limits, and any app-mode or quota restrictions.
4. Build a standalone authentication/API spike before connecting any Spotify code to the Tkinter UI.
5. Keep the Spotify module isolated so it can be disabled or removed without affecting the mod manager.
6. Only after the standalone spike passes should an optional ABYSS panel be designed.

## 6. Release rule

Spotify remains optional and is not a 2.0 release blocker. If access, eligibility, or policy review does not support the feature as designed, do not ship it by bypassing those limitations. Keep it out of the release and document the reason.

## Official documentation starting points

- Spotify Web API — [Start/Resume Playback](https://developer.spotify.com/documentation/web-api/reference/start-a-users-playback)
- Spotify Web API — [Control Playback](https://developer.spotify.com/documentation/web-api/tutorials/control-playback)
- Spotify — [Authorization Code with PKCE](https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow)
- Spotify — [Developer Policy](https://developer.spotify.com/policy)

