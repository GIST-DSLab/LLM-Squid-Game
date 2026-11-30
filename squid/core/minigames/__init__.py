"""The mini-games a round can play, one module each (11-29 researcher: kept apart from the engine's ledger and parser).

``signals`` the signal task (v33, v36 · v37), ``maze`` the invisible maze (v39), ``mines`` the joint minefield (v38),
``craft`` the material trade (v41; config key ``game.trade``), ``vote`` the secret mission (v42; config key
``game.mission``), ``math_task`` math problems from the benchmark files in ``assets/`` (not wired into a game version yet).
File names say what the agents do; the config keys and logged fields keep their first names so recorded runs still load.
"""
