# bdo-empire

## About

Given a contribution point limit and price list this program will find the
optimum allocation of the points to maximize a Worker Node Empire's value.

It
  - generates a json file to import into [Workerman][workerman]
  - uses workers of level 40 with average stats.
  - uses workers with optimum skills learned.
  - assumes all drops are sent to storage with zero cost (Calpheon).

and, when specified, it
  - accounts for p2w bonus lodging.
  - accounts for workshop reserved _lodging cost_ but not profits or the workshop itself.
  - accounts for forced taken node connections for Grinding.
  - optimizes _lodging cost_ for Farming Fence workers into any available town  
    (by selecting fences in the force taken list).
  - extends _lodging and worker nodes_ from a base empire exported from Workerman.

It does not
  - account for CP spent outside of the Node Empire.

This program uses the HiGHS High Performance Optimization Software to solve
the MIP using branch and cut. The parameters chosen guarantee the result is
within 0.01% of the optimum value but in practice it is optimum for all test
cases used during the development and testing of the model. If exact results
are desired the `main.py` source can be edited such that `optimize_config`
`top_n`, `nearest_n` are increased to at least `10`, `10` respectively but do
this with caution because the runtime can and will increase to multiple hours.

**NOTE:**  Every change in input or options can alter the runtime! There is no
real average . All of the individual bench cases for v0.8.0 completed in < 1h20m
when testing every increment of 25 from 50 to 625. The majority of those
completed < 10 minutes. Good luck, be patient, and if needed use the 'stop'
button to use the best solution found so far which is usually the resulting
optimal solution if you let it run for ~30 minutes.


## Installation

Using pipx: `pipx install bdo-empire`  
Using pip: `pip install bdo-empire`

## Updating to latest version

Using pipx: `pipx upgrade bdo-empire`  
Using pip: `pip install bdo-empire -U`

## Usage

**Requirements**
  - python >= 3.12
  - an exported price list* from [Workerman settings page][settings].
  - optional; an exported modifiers list from [Workerman modifiers page][modifiers]
    (click `▶Advanced`).
  - optional; an exported 'base' empire from the [Workerman][workerman] page.

\* Use the 'reload' button on workerman's setting page prior to exporting.

**Start the program**

Installed using pipx: `empire-optimizer.exe`  
Installed using pip: `python -m bdo_empire.main`


Fill in the required fields, click **Optimize** and then wait.

## Goal based planning (Item Goals)

Instead of pure silver, the optimizer can first guarantee minimum daily
quantities of chosen node items (e.g. Trace of Nature, timber, alchemy herbs)
and then spend the remaining CP on silver. Select a goals file in the
**Item Goals** field:

```json
{"items": {"5960": 40, "4601": 200}}
```

Keys are item keys, values are expected items per day. Goals are soft: if the CP
budget can't reach a goal the solver gets as close as it can, and the console
prints the expected quantity of every goal after the solve.

**From crafting targets.** `craft_goals` expands crafted items (cooking,
alchemy, processing recipes from bdocodex) and workshop trade crates down to the
node items they need, and writes a file the Item Goals field accepts:

```
python -m bdo_empire.craft_goals targets.json goals.json
```

```json
{
  "targets": {"1399": 10, "9601": 10, "9609": 10},
  "crates": {"9609": 5},
  "buy": [9059]
}
```

`targets` are crafted units per day (1399 Harmony Draught, 9601 Balenos Meal,
9609 Valencia Meal), `crates` are workshop crate recipe keys per day and `buy`
lists items never to expand. The output also lists the items to buy (vendor or
market only), the crafting steps and the ingredients that accept substitutes.
Recipes come from the item base of this computer; add `--refresh` to read bdocodex now.
The first recipe kind in `KIND_PRIORITY` wins when an item has several
recipes; force one with `"recipe_choice": {"item": "mrecipe-<id>"}`.

**Trade crates ranking.**

```
python -m bdo_empire.trade_crates rank --level 91 --region sa --out ranking.json
```

Ranks every workshop crate by profit over selling its materials, at the best
craft town and trade manager, using Workerman's pricing: distance bonus (capped
at +150%), trade level bargain (0.5% per level, Guru 1 = 91) and transport fee.
Workshop worker time and wagon CP are not included.


[workerman]:https://shrddr.github.io/workerman
[settings]:https://shrddr.github.io/workerman/settings
[modifiers]:https://shrddr.github.io/workerman/modifiers
[release]:https://github.com/thell/bdo-empire/releases/latest
