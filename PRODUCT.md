# Product

<!-- impeccable:product-schema 1 -->

> Facts below were inferred from the repository and the owner's messages in the project thread
> (no interview round was possible: the owner works asynchronously). Items marked *(inferred)*
> are open to correction.

## Platform

Windows desktop, frozen with PyInstaller. The app's window is WebView2 (Edge's Chromium, via
pywebview) over pages served on 127.0.0.1: `src/bdo_empire/web` (menu, Meu personagem), the
bundled Workerman and the mission guide. The journey is still a customtkinter window that the
app opens; it moves into the web pages in a later step.

## Users

Black Desert players who run worker empires and want a goals file for the BDO Empire optimizer
without editing JSON by hand. Portuguese-speaking (BR), playing on the SA market by default.
They are not necessarily technical; the owner asked for a journey that "guides anyone".

## Product Purpose

The goals wizard (`bdo-goals-wizard.exe`, "Assistente do Blight") walks the player through five
stages (Mochila, Ritmo, Caravana, Compras, Pergaminho) and writes `goals.json` (node material
shares for the optimizer's Item Goals field), `metas.json` (the choices) and an optional
shopping list CSV. Success: a valid goals file saved and handed to the optimizer.

## Positioning

A planning tool with a host: Blight, a grumpy raccoon with acid, dark, passive-aggressive humour,
reacts to every choice and hands out XP and achievements. The jokes are part of the product.

## Operating Context

Used on a gaming PC, often on a second monitor while Black Desert runs fullscreen; dark room,
long sessions *(inferred)*. Data comes from BDO game data and market prices downloaded at runtime.

## Capabilities and Constraints

- Five-stage flow; stage logic, file formats and the optimizer contract must not change.
- Item icons come from the game data; item grade colours carry game meaning.
- Crate ranking by trade level and market region; search over all crates (profitable and not).
- Must run as a single portable exe with no installed fonts or runtimes.
- UI language: Portuguese (BR).

## Brand Commitments

- Host: Blight, a raccoon (name and personality pinned by the owner).
- Visual direction pinned by the owner: Art Deco, aged gold and elegant black, UI inspired by
  the menus of Clair Obscur: Expedition 33 (inspiration only, no game assets).

## Evidence on Hand

Real game data (items, recipes, crates, node counts) and live market prices. No testimonials or
claims to display.

## Product Principles

1. The player always knows which of the five stages they are in and what is left.
2. Numbers that decide money (profit, cost) are the most legible thing on screen.
3. Blight comments; he never blocks the task.
4. Nothing is lost: every choice can be undone before saving.
