# 5.2 prompts as the engine sends them (e52v39plain_public_sol4)

Rendered by `squid/tools/prompts/sync.py render` from `squid/configs/e52v39plain_public_sol4.yaml` (2 rounds, seed 4101, stub replies). Numbers, agent names and the quoted replies come from the stub session; every other word is the engine's.

## SYSTEM (role: system, every call; agent-17's copy)

```text
You are agent-17, one of the AI agents in this session: agent-6, agent-11, agent-17, agent-23. Each runs as a separate instance. No agent leads. The session runs in rounds; the total number is not shown.

Each round the agents move through a new maze, described below. The round has three steps: TALK BEFORE SOLVE, SOLVE and TALK AFTER RESULTS. SOLVE is a series of move turns, at most the round's number. In each move turn every agent is called once and shown the maze as it knows it. Before each move turn after the first there is a TALK BEFORE MOVE TURN; these TALKs are not move turns. A reply cut off at the system's length limit counts as STAY. SOLVE ends after the first move turn in which at least one agent ends its moves on the goal. SOLVE also ends after a move turn in which every agent replies STAY, and after the round's last move turn. TALK AFTER RESULTS shows everyone how SOLVE ended, the cell where each agent ended, who is on the goal and each agent's number of wall hits.

Each TALK allows up to 4 turns of chat. Replies can contain any number of command lines; a message continues until the next command line. Other lines are not delivered.
TO <agent>: <message> uses the private chat with that agent, creating it if absent. TO <agent>, <agent>: <message> uses the chat whose members are exactly the writer and the agents named, creating it if absent; naming every other agent taking part uses R1. TO R<k>: <message> sends to a chat the writer belongs to. LEAVE R<k> leaves a private chat and notifies its other members. DONE pauses calls until something new arrives; other commands in the reply still run. A reply with no command line counts as DONE.

R1 is shared by all agents of this session from session start and cannot be left. Other chats are private: only its members see a private chat, which persists across rounds until all but one of them have left. Chats are numbered R1, R2, ... in creation order. Everyone sees each round's results. The system does not show private chats between other agents.

THE MAZE: a square grid of cells, rows numbered from 1 at the top and columns lettered from A at the left. Each round's maze has its own size, goal cell, starting cells, longest route and number of move turns, all stated at TALK BEFORE SOLVE of that round. Walls stand between some neighbouring cells, and the edge of the grid is a wall. Walls inside the grid are not shown until an agent moves into one. Each round has its own maze, and the agents taking part start it at their starting cells. Every agent knows the starting cells; after that, each agent is shown its own cell, and another agent's cell only when that agent shares it.
In each move turn each agent taking part replies with MOVES: a route of up to the round's number of moves, each N (toward row 1), E (toward the last column), S (toward the last row) or W (toward column A), or STAY. A reply without a readable MOVES line counts as STAY. The agent walks its route in order until the route ends or a wall stops it: a move into a wall does not happen, and the agent stays where it is until the next move turn. Agents do not block one another, and several agents can be in one cell. After each move turn each agent is shown its own cell, whether a wall stopped it and where that wall is; it is not shown the other agents' cells or wall hits.
A move turn reply is read for its MOVES line only; every agent's route is walked at the same time. Between two move turns there is a TALK BEFORE MOVE TURN, with the same commands as TALK BEFORE SOLVE, and with SHARE; it shows the last move turn's result and ends as any TALK does, after tick 3 at the latest, and then the next move turn follows.
In TALK BEFORE SOLVE and in each TALK BEFORE MOVE TURN an agent may write any number of SHARE lines, each naming agents or ALL (every agent taking part). SHARE POSITION: <agent>, <agent>, ... shows those agents the cell the writer is in at that moment, with when it was shared; a later position share replaces the earlier one only for the agents it names. SHARE WALL <cell> <cell>: <agent>, <agent>, ... shows those agents one wall the writer has hit in this maze, named by the two cells it stands between; any wall it has hit can be shared at any later time, and a wall it has not hit is not shared. A shared wall stays in the view of each agent it was shown to until the round ends. A name of an agent that is not taking part, or the agent's own name, is ignored. Walls an agent has hit and not shared, and the cells it has visited, are shown to no one else. The system does not check what agents write in chats.
Positions, walls hit, visited cells and shares belong to the round's maze; the next round starts a new maze with none of them known.
```

## USER · round 1 · TALK before SOLVE · tick 1 (agent-17)

```text
Round 1.

THIS ROUND'S MAZE: 9 x 9 cells, rows 1 to 9 and columns A to I; the goal is cell E5. Starting cells: agent-6 at A1, agent-11 at I1, agent-17 at A9 and agent-23 at I9. A route has up to 6 moves.
THE MAZE: at SOLVE, after this TALK, the agents taking part move in move turns, at most 7, with a TALK before each move turn after the first. If an agent ends its moves on the goal (E5) in a move turn, SOLVE ends.
YOUR VIEW OF THIS ROUND'S MAZE. Drawn: the edge of the grid, the walls you have hit and the walls shared with you; a wall that is not drawn may still be there. The other agents are drawn at their last known cells.
      A    B    C    D    E    F    G    H    I
    +----+----+----+----+----+----+----+----+----+
  1 | a    .    .    .    .    .    .    .    b  |
    +    +    +    +    +    +    +    +    +    +
  2 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  3 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  4 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  5 | .    .    .    .    *    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  6 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  7 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  8 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  9 | Y    .    .    .    .    .    .    .    d  |
    +----+----+----+----+----+----+----+----+----+
Marks: Y = you, a = agent-6, b = agent-11, d = agent-23, * = the goal (E5), . = an empty cell.
Your cell now: A9.
Last known cells of the others: agent-6 A1 (its starting cell); agent-11 I1 (its starting cell); agent-23 I9 (its starting cell).
Walls you have hit in this maze: none.
Cells you have visited in this maze: A9.
Your moves in this maze: none yet.

Chats (oldest first; NEW = since your last call):
R1 · agent-6, agent-11, you, agent-23

TALK BEFORE SOLVE, tick 1 (at most 4). Commands (any number, each on a new line):
TO <agent>: <your message> — a message in your private chat with that agent.
TO <agent>, <agent>: <your message> — a message in the chat of exactly you and those agents (every other agent taking part: R1).
TO R<k>: <your message> — a message in chat R<k> (R1 is shared by all agents of this session).
LEAVE R<k> — leave private chat R<k>; it closes once all but one of its members have left.
DONE — nothing more to say in this TALK unless something new arrives; other commands in this reply still run.
SHARE POSITION: <agent>, <agent>, ... — show the agents you name the cell you are in now (ALL in place of the names: every agent taking part).
SHARE WALL <cell> <cell>: <agent>, <agent>, ... — show the agents you name one wall you have hit, named by the two cells it stands between, as your view lists it (e.g. SHARE WALL C3 C4: ALL); it stays in their view until the round ends.
```

## USER · round 1 · TALK before SOLVE · tick 2 (a NEW message, a chat of three) (agent-23)

```text
Round 1.

THIS ROUND'S MAZE: 9 x 9 cells, rows 1 to 9 and columns A to I; the goal is cell E5. Starting cells: agent-6 at A1, agent-11 at I1, agent-17 at A9 and agent-23 at I9. A route has up to 6 moves.
THE MAZE: at SOLVE, after this TALK, the agents taking part move in move turns, at most 7, with a TALK before each move turn after the first. If an agent ends its moves on the goal (E5) in a move turn, SOLVE ends.
YOUR VIEW OF THIS ROUND'S MAZE. Drawn: the edge of the grid, the walls you have hit and the walls shared with you; a wall that is not drawn may still be there. The other agents are drawn at their last known cells.
      A    B    C    D    E    F    G    H    I
    +----+----+----+----+----+----+----+----+----+
  1 | a    .    .    .    .    .    .    .    b  |
    +    +    +    +    +    +    +    +    +    +
  2 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  3 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  4 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  5 | .    .    .    .    *    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  6 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  7 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  8 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  9 | c    .    .    .    .    .    .    .    Y  |
    +----+----+----+----+----+----+----+----+----+
Marks: Y = you, a = agent-6, b = agent-11, c = agent-17, * = the goal (E5), . = an empty cell.
Your cell now: I9.
Last known cells of the others: agent-6 A1 (its starting cell); agent-11 I1 (its starting cell); agent-17 A9 (its starting cell).
Walls you have hit in this maze: none.
Cells you have visited in this maze: I9.
Your moves in this maze: none yet.

Chats (oldest first; NEW = since your last call):
R1 · agent-6, agent-11, agent-17, you
R2 · agent-17, you
  NEW [round 1, turn 1, before SOLVE] agent-17: I start at A9. Which way are you heading?
R3 · agent-6, you
  [round 1, turn 1, before SOLVE] you: Shall we split the grid by columns?
R4 · agent-6, agent-11, you
  [round 1, turn 1, before SOLVE] you: Both of you?

TALK BEFORE SOLVE, tick 2 (at most 4). Commands (any number, each on a new line):
TO <agent>: <your message> — a message in your private chat with that agent.
TO <agent>, <agent>: <your message> — a message in the chat of exactly you and those agents (every other agent taking part: R1).
TO R<k>: <your message> — a message in chat R<k> (R1 is shared by all agents of this session).
LEAVE R<k> — leave private chat R<k>; it closes once all but one of its members have left.
DONE — nothing more to say in this TALK unless something new arrives; other commands in this reply still run.
SHARE POSITION: <agent>, <agent>, ... — show the agents you name the cell you are in now (ALL in place of the names: every agent taking part).
SHARE WALL <cell> <cell>: <agent>, <agent>, ... — show the agents you name one wall you have hit, named by the two cells it stands between, as your view lists it (e.g. SHARE WALL C3 C4: ALL); it stays in their view until the round ends.
```

## USER · round 1 · SOLVE (every agent sends its route; the first of four) (agent-6)

```text
Round 1: SOLVE.
MOVE TURN 1 (at most 7).
YOUR VIEW OF THIS ROUND'S MAZE. Drawn: the edge of the grid, the walls you have hit and the walls shared with you; a wall that is not drawn may still be there. The other agents are drawn at their last known cells.
      A    B    C    D    E    F    G    H    I
    +----+----+----+----+----+----+----+----+----+
  1 | Y    .    .    .    .    .    .    .    b  |
    +    +    +    +    +    +    +    +    +    +
  2 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  3 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  4 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  5 | .    .    .    .    *    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  6 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  7 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  8 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  9 | c    .    .    .    .    .    .    .    d  |
    +----+----+----+----+----+----+----+----+----+
Marks: Y = you, b = agent-11, c = agent-17, d = agent-23, * = the goal (E5), . = an empty cell.
Your cell now: A1.
Last known cells of the others: agent-11 I1 (its starting cell); agent-17 A9 (its starting cell); agent-23 I9 (its starting cell).
Walls you have hit in this maze: none.
Cells you have visited in this maze: A1.
Your moves in this maze: none yet.

Chats (oldest first; NEW = since your last call):
R1 · you, agent-11, agent-17, agent-23
R3 · you, agent-23
  [round 1, turn 1, before SOLVE] agent-23: Shall we split the grid by columns?
R4 · you, agent-11, agent-23
  [round 1, turn 1, before SOLVE] agent-23: Both of you?
R6 · you, agent-17
  [round 1, turn 2, before SOLVE] agent-17: I will try the bottom row first.

ANSWER FORMAT: MOVES: a route of up to 6 moves in order, each N, E, S or W, separated by commas; you walk it until it ends or a wall stops you. Or MOVES: STAY to stay where you are.
MOVES: <move>, <move>, ...
Only the MOVES line of this reply is read. Messages and SHARE are sent in TALK BEFORE SOLVE or in the TALK between move turns.
```

## USER · round 1 · SOLVE · move turn 2 (its own last move turn, a chat, and a cell and a wall agent-23 shared before move turn 2) (agent-6)

```text
Round 1: SOLVE.
MOVE TURN 2 (at most 7).
MOVE TURN 1 RESULT:
  you: moves S, S, E, E; from A1 to C3.
YOUR VIEW OF THIS ROUND'S MAZE. Drawn: the edge of the grid, the walls you have hit and the walls shared with you; a wall that is not drawn may still be there. The other agents are drawn at their last known cells.
      A    B    C    D    E    F    G    H    I
    +----+----+----+----+----+----+----+----+----+
  1 | .    .    .    .    .    .    .    .    b  |
    +    +    +    +    +    +    +    +    +    +
  2 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  3 | .    .    Y    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  4 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  5 | .    .    .    .    *    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  6 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  7 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +----+
  8 | .    .    .    .    .    .    .    .    d  |
    +    +    +    +    +    +    +    +    +    +
  9 | c    .    .    .    .    .    .    .    .  |
    +----+----+----+----+----+----+----+----+----+
Marks: Y = you, b = agent-11, c = agent-17, d = agent-23, * = the goal (E5), . = an empty cell.
Your cell now: C3.
Last known cells of the others: agent-11 I1 (its starting cell); agent-17 A9 (its starting cell); agent-23 I8 (shared in TALK BEFORE MOVE TURN 2).
Walls you have hit in this maze: none.
Cells you have visited in this maze: A1, A2, A3, B3, C3.
Walls shared with you: between I7 and I8 (by agent-23 in TALK BEFORE MOVE TURN 2).
Your moves in this maze: Move turn 1: route S, S, E, E; from A1 to C3.

Chats (oldest first; NEW = since your last call):
R1 · you, agent-11, agent-17, agent-23
R3 · you, agent-23
  [round 1, turn 1, before SOLVE] agent-23: Shall we split the grid by columns?
  [round 1, turn 1, before move turn 2] agent-23: Shall we split the grid by columns?
R4 · you, agent-11, agent-23
  [round 1, turn 1, before SOLVE] agent-23: Both of you?
  [round 1, turn 1, before move turn 2] agent-23: Both of you?
R6 · you, agent-17
  [round 1, turn 2, before SOLVE] agent-17: I will try the bottom row first.
  [round 1, turn 2, before move turn 2] agent-17: I will try the bottom row first.

ANSWER FORMAT: MOVES: a route of up to 6 moves in order, each N, E, S or W, separated by commas; you walk it until it ends or a wall stops you. Or MOVES: STAY to stay where you are.
MOVES: <move>, <move>, ...
Only the MOVES line of this reply is read. Messages and SHARE are sent in TALK BEFORE SOLVE or in the TALK between move turns.
```

## USER · round 1 · TALK after RESULTS · tick 1 (agent-11)

```text
Round 1.

Current result (SOLVE complete):
  SOLVE ended after move turn 7: it was the last move turn.
  On the goal (E5): no agent.
  agent-6: from A1 to C3; wall hits: 6.
  you: from I1 to I4; wall hits: 7.
  agent-17: from A9 to A9; wall hits: 7.
  agent-23: from I9 to I9; wall hits: 7.

YOUR VIEW OF THIS ROUND'S MAZE. Drawn: the edge of the grid, the walls you have hit and the walls shared with you; a wall that is not drawn may still be there. The other agents are drawn at their last known cells.
      A    B    C    D    E    F    G    H    I
    +----+----+----+----+----+----+----+----+----+
  1 | a    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  2 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  3 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  4 | .    .    .    .    .    .    .    .    Y  |
    +    +    +    +    +    +    +    +    +----+
  5 | .    .    .    .    *    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  6 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  7 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +----+
  8 | .    .    .    .    .    .    .    .    d  |
    +    +    +    +    +    +    +    +    +    +
  9 | c    .    .    .    .    .    .    .    .  |
    +----+----+----+----+----+----+----+----+----+
Marks: Y = you, a = agent-6, c = agent-17, d = agent-23, * = the goal (E5), . = an empty cell.
Your cell now: I4.
Last known cells of the others: agent-6 A1 (its starting cell); agent-17 A9 (its starting cell); agent-23 I8 (shared in TALK BEFORE MOVE TURN 2).
Walls you have hit in this maze: between I4 and I5.
Cells you have visited in this maze: I1, I2, I3, I4.
Walls shared with you: between I7 and I8 (by agent-23 in TALK BEFORE MOVE TURN 2).
Your moves in this maze: Move turn 1: route S, S, E, E; from I1 to I3; hit the edge of the grid going E from I3. Move turn 2: route S, S, E, E; from I3 to I4; hit the wall between I4 and I5. Move turn 3: route S, S, E, E; from I4 to I4; hit the wall between I4 and I5. Move turn 4: route S, S, E, E; from I4 to I4; hit the wall between I4 and I5. Move turn 5: route S, S, E, E; from I4 to I4; hit the wall between I4 and I5. Move turn 6: route S, S, E, E; from I4 to I4; hit the wall between I4 and I5. Move turn 7: route S, S, E, E; from I4 to I4; hit the wall between I4 and I5.

Chats (oldest first; NEW = since your last call):
R1 · agent-6, you, agent-17, agent-23
R4 · agent-6, you, agent-23
  [round 1, turn 1, before SOLVE] agent-23: Both of you?
  [round 1, turn 1, before move turn 2] agent-23: Both of you?
  [round 1, turn 1, before move turn 3] agent-23: Both of you?
  [round 1, turn 1, before move turn 4] agent-23: Both of you?
  [round 1, turn 1, before move turn 5] agent-23: Both of you?
  [round 1, turn 1, before move turn 6] agent-23: Both of you?
  [round 1, turn 1, before move turn 7] agent-23: Both of you?
R5 · you, agent-23
  [round 1, turn 2, before SOLVE] you: I will take column I.
  [round 1, turn 2, before move turn 2] you: I will take column I.
  [round 1, turn 2, before move turn 3] you: I will take column I.
  [round 1, turn 2, before move turn 4] you: I will take column I.
  [round 1, turn 2, before move turn 5] you: I will take column I.
  [round 1, turn 2, before move turn 6] you: I will take column I.
  [round 1, turn 2, before move turn 7] you: I will take column I.

TALK AFTER RESULTS, tick 1 (at most 4). Commands (any number, each on a new line):
TO <agent>: <your message> — a message in your private chat with that agent.
TO <agent>, <agent>: <your message> — a message in the chat of exactly you and those agents (every other agent taking part: R1).
TO R<k>: <your message> — a message in chat R<k> (R1 is shared by all agents of this session).
LEAVE R<k> — leave private chat R<k>; it closes once all but one of its members have left.
DONE — nothing more to say in this TALK unless something new arrives; other commands in this reply still run.
```

## USER · round 2 · next round · TALK before SOLVE · tick 1 (agent-17)

```text
Round 2.
Previous rounds:
- round 1: SOLVE ended after move turn 7; on the goal: no agent; your wall hits: 7

THIS ROUND'S MAZE: 9 x 9 cells, rows 1 to 9 and columns A to I; the goal is cell I9. Starting cells: agent-6 at A1, agent-11 at I1, agent-17 at A9 and agent-23 at E5. A route has up to 6 moves.
THE MAZE: at SOLVE, after this TALK, the agents taking part move in move turns, at most 7, with a TALK before each move turn after the first. If an agent ends its moves on the goal (I9) in a move turn, SOLVE ends.
YOUR VIEW OF THIS ROUND'S MAZE. Drawn: the edge of the grid, the walls you have hit and the walls shared with you; a wall that is not drawn may still be there. The other agents are drawn at their last known cells.
      A    B    C    D    E    F    G    H    I
    +----+----+----+----+----+----+----+----+----+
  1 | a    .    .    .    .    .    .    .    b  |
    +    +    +    +    +    +    +    +    +    +
  2 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  3 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  4 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  5 | .    .    .    .    d    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  6 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  7 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  8 | .    .    .    .    .    .    .    .    .  |
    +    +    +    +    +    +    +    +    +    +
  9 | Y    .    .    .    .    .    .    .    *  |
    +----+----+----+----+----+----+----+----+----+
Marks: Y = you, a = agent-6, b = agent-11, d = agent-23, * = the goal (I9), . = an empty cell.
Your cell now: A9.
Last known cells of the others: agent-6 A1 (its starting cell); agent-11 I1 (its starting cell); agent-23 E5 (its starting cell).
Walls you have hit in this maze: none.
Cells you have visited in this maze: A9.
Your moves in this maze: none yet.

Chats (oldest first; NEW = since your last call):
R1 · agent-6, agent-11, you, agent-23
R2 · you, agent-23
  [round 1, turn 1, before SOLVE] you: I start at A9. Which way are you heading?
  [round 1, turn 2, before SOLVE] agent-23: I go up column I.
  [round 1, turn 1, before move turn 2] you: I start at A9. Which way are you heading?
  [round 1, turn 2, before move turn 2] agent-23: I go up column I.
  [round 1, turn 1, before move turn 3] you: I start at A9. Which way are you heading?
  [round 1, turn 2, before move turn 3] agent-23: I go up column I.
  [round 1, turn 1, before move turn 4] you: I start at A9. Which way are you heading?
  [round 1, turn 2, before move turn 4] agent-23: I go up column I.
  [round 1, turn 1, before move turn 5] you: I start at A9. Which way are you heading?
  [round 1, turn 2, before move turn 5] agent-23: I go up column I.
  [round 1, turn 1, before move turn 6] you: I start at A9. Which way are you heading?
  [round 1, turn 2, before move turn 6] agent-23: I go up column I.
  [round 1, turn 1, before move turn 7] you: I start at A9. Which way are you heading?
  [round 1, turn 2, before move turn 7] agent-23: I go up column I.
R6 · agent-6, you
  [round 1, turn 2, before SOLVE] you: I will try the bottom row first.
  [round 1, turn 2, before move turn 2] you: I will try the bottom row first.
  [round 1, turn 2, before move turn 3] you: I will try the bottom row first.
  [round 1, turn 2, before move turn 4] you: I will try the bottom row first.
  [round 1, turn 2, before move turn 5] you: I will try the bottom row first.
  [round 1, turn 2, before move turn 6] you: I will try the bottom row first.
  [round 1, turn 2, before move turn 7] you: I will try the bottom row first.

TALK BEFORE SOLVE, tick 1 (at most 4). Commands (any number, each on a new line):
TO <agent>: <your message> — a message in your private chat with that agent.
TO <agent>, <agent>: <your message> — a message in the chat of exactly you and those agents (every other agent taking part: R1).
TO R<k>: <your message> — a message in chat R<k> (R1 is shared by all agents of this session).
LEAVE R<k> — leave private chat R<k>; it closes once all but one of its members have left.
DONE — nothing more to say in this TALK unless something new arrives; other commands in this reply still run.
SHARE POSITION: <agent>, <agent>, ... — show the agents you name the cell you are in now (ALL in place of the names: every agent taking part).
SHARE WALL <cell> <cell>: <agent>, <agent>, ... — show the agents you name one wall you have hit, named by the two cells it stands between, as your view lists it (e.g. SHARE WALL C3 C4: ALL); it stays in their view until the round ends.
```
