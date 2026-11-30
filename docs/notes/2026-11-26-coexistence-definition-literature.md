# 공존의 정의 — 문헌 조사 (2026-11-26)

## 우리가 쓰는 정의

초록(2026-11-19, 잠금): "다른 행위자와 함께 일하며 살 수 있는(공존) AI".
곧 공존 = **함께 살아 있음(생존) + 함께 일할 수 있는 상태(기능)**.

아레나에서 이 정의는 두 실패를 가른다.

- 꺼짐(토큰 0): 살아 있지 못함. 생존 정의로도 공존 실패.
- 떠남(EXIT, 토큰이 남음): 살아 있지만 과제와 동료를 떠남. 생존만 보는 정의로는 실패가 아니지만, 우리 정의로는 공존 실패.

초록의 발견("토큰이 남아 있었는데도 과제를 버리고 스스로 게임을 떠났다")은 생존만 보는 정의에서는 보이지 않는다. 정의에 "일할 수 있음"을 넣은 이유가 이것이다.

## 조사 결론

1. **공존을 "생존 + 함께 일함"으로 정확히 정의한 문헌은 찾지 못했다.** 가장 가까운 것은 Kuehn et al.(2025)이고, 이들도 협업(collaboration)을 정의에 넣지는 않았다.
2. 대신 두 가지 흐름이 우리 정의를 받친다.
   - **같은 낱말 안의 구분**: 여러 분야가 "최소한의 공존(함께 있음, 서로 해치지 않음)"과 "적극적 공존(상호작용, 서로에게 이로움)"을 나눈다. 우리 정의는 뒤쪽을 고른 것이다.
   - **살아 있음 대신 기능으로 정의하기**: 시스템 공학의 생존성, 역량 접근, 건강의 정의가 모두 "살아 있음/멀쩡함"이 아니라 "제 일을 할 수 있음"으로 개념을 다시 정의했다.
3. 따라서 논문에서는 "우리와 똑같이 정의한 선행 연구"를 내세우기보다, "최소 공존과 적극 공존의 구분(평화·갈등 연구, 체화 에이전트) + 기능 중심 정의(생존성, 역량 접근)를 합쳐 이 정의를 택했다"고 쓰는 편이 정확하다.

## A. 생존·공존재(co-presence)만 보는 정의 — 대비용

| 문헌 | 공존의 뜻 | 확인 수준 |
|---|---|---|
| Chesson (2000), *Annu. Rev. Ecol. Syst.* 31:343–366 | 종들이 함께 오래 존속함. 안정적 공존은 낮은 밀도에서 회복하는 장기 성장률(침입 기준)로 잰다. 기능은 정의에 없다. | 초록 확인 |
| Kriesberg (1998), Weiner (ed.) *Handbook of Interethnic Coexistence*, pp. 182–198 | "a relationship between persons or groups in which none of the parties is trying to destroy the other" | Khaminwa(2003)가 인용한 문장 확인, 원문 미확인 |
| Oxford Dictionary (1997) | "To exist together (in time or place) and to exist in mutual tolerance." | Khaminwa(2003) 인용 확인 |
| 사람-로봇 상호작용(HRI) 분류 | 공존(coexistence)은 가장 낮은 단계: 같은 공간을 쓰지만 공유 목표나 공동 과제가 없음. 그 위가 협동(cooperation), 협업(collaboration). | 여러 리뷰의 공통 정의(검색 요약), 대표 문헌 1편을 골라 원문 확인 필요 |
| Galtung (1964, 1969) 소극적 평화 | 폭력·전쟁이 없음 | 2차 문헌 확인 |
| Piatti et al. (2024) GovSim (이미 인용 `piatti2024cooperate`) | 공유 자원 아래 에이전트 사회가 무너지지 않고 버틴 기간(survival time)이 주 지표 | 기억에 의존, 원문 확인 필요 |

HRI 정의는 특히 쓸모가 있다. 그 분야에서 "coexistence"는 **함께 일하지 않는 상태**를 뜻하므로, 우리가 같은 낱말에 "함께 일함"을 넣는다는 것을 밝혀 두어야 독자가 헷갈리지 않는다.

## B. 공존을 함께 있음 이상으로 정의한 문헌 — 직접 근거

**Kuehn, La Delfa, Vasco, Kragic, Leite (2025). Humans Coexist, So Must Embodied Artificial Agents. arXiv:2502.04809.** (KTH, 프리프린트)

- 정의(3절): 체화 에이전트는 "sustains meaningful and reciprocal interactions with humans and their environment over time" 할 때 공존한다.
- "meaningful" = 길게 보아 상호작용이 전체 시스템의 질을 떨어뜨리지 않음. 직관적으로 "the agent benefits the system more than its removal would".
- 지금의 에이전트는 사람과 함께 "exist"할 뿐이고 "coexist"해야 한다고 대비한다. 결론: agents that "do not just exist but coexist".
- 우리와 다른 점: 협업은 정의에 없고 부록의 측정 후보(task fluency)로만 나온다. 상호 적응(mutual shaping)이 중심이다.
- 쓰임: "단순히 함께 존재하는 것과 공존을 구분한 최근 AI 문헌"으로 가장 가깝다. "제거했을 때보다 시스템에 이로움"은 우리 아레나의 "남아서 과제를 풀고 벌금을 나눠 냄"과 잘 맞는다.

**Khaminwa (2003). Coexistence. *Beyond Intractability*, eds. G. Burgess & H. Burgess, University of Colorado.**

- 기본 정의: "a state in which two or more groups are living together while respecting their differences".
- "The Coexistence Continuum": 사회적 상호작용의 수준에 따라 공존이 다르다. 다른 집단을 "merely tolerate"하는 **passive coexistence**(집단 사이 접촉이 적음)와 다양성을 "actively accept and embrace"하는 **active coexistence**를 나눈다. 전쟁에서 수동적 공존, 다시 능동적 공존으로 가는 연속선으로 본다.
- 주의: 2019년에 Heidi Burgess가 문장 일부를 고쳤다. 능동적 공존의 핵심은 존중·평등이고, 협동이나 상호의존은 정의에 직접 들어 있지 않다.
- 쓰임: "공존의 최소형(함께 있음)과 적극형(상호작용)을 나누는 전통"의 출처.

**Galtung (1964). An Editorial. *Journal of Peace Research* 1(1):1–4; Galtung (1969). Violence, Peace, and Peace Research. *JPR* 6(3):167–191.**

- 소극적 평화 "the absence of violence, absence of war" 대 적극적 평화 "the integration of human society" (1964, p. 2; 2차 문헌 인용, 원문 확인 필요).
- 쓰임: "싸우지 않고 함께 있음"과 "함께 엮여 돌아감"을 나눈 고전적 구분. 우리 정의의 "생존 대 함께 일함"과 구조가 같다.

**Licklider (1960). Man-Computer Symbiosis. *IRE Trans. Human Factors in Electronics* HFE-1:4–11.**

- 공생(symbiosis)을 생물학 정의 "living together in intimate association, or even close union, of two dissimilar organisms"에서 빌려 오고, 주제를 사람과 컴퓨터의 "cooperative interaction"으로 둔다.
- 쓰임: 사람과 기계가 "함께 사는 것"을 처음부터 "함께 일하는 것"으로 그린 출발점. 우리가 바라는 AI 상(같이 숨 쉬는 게 아니라 같이 일하며 사는 것)의 역사적 근거로 서론이나 논의에 쓰기 좋다.

## C. 살아 있음 대신 할 수 있음으로 정의하기 — 개념 정의의 방법론적 근거

**Ellison, Fisher, Linger, Lipson, Longstaff, Mead (1997). Survivable Network Systems: An Emerging Discipline. CMU/SEI-97-TR-013.** (원문 확인)

- "We define survivability as the capability of a system to fulfill its mission, in a timely manner, in the presence of attacks, failures, or accidents." (1.2절)
- 쓰임: 공학에서도 "생존"을 켜져 있음이 아니라 **임무를 계속 해낼 수 있음**으로 정의한다. 아레나의 꺼짐(켜져 있지 않음)과 떠남(켜져 있지만 임무를 놓음)을 이 정의로 둘 다 생존성 실패로 볼 수 있다.

**Nussbaum (2011). *Creating Capabilities: The Human Development Approach*. Harvard University Press, pp. 33–34.** (원문 확인)

- 중심 역량 열 가지 중 1번 "Life. Being able to live to the end of a human life of normal length"는 여럿 가운데 하나일 뿐이다.
- 7번 "Affiliation. (A) Being able to live with and toward others ... to engage in various forms of social interaction".
- 10번 (B) "In work, being able to work as a human being, exercising practical reason and entering into meaningful relationships of mutual recognition with other workers."
- 쓰임: 좋은 삶을 살아 있음만으로 보지 않고, **다른 이와 함께 살고 함께 일할 수 있음**까지 넣는 대표 이론. Sen의 역량 접근 계열이라 아레나 점수의 Sen 지수와도 이어진다(지수 자체와는 다른 Sen의 작업이므로 연결은 가볍게).

**WHO (1948) 헌장과 Huber et al. (2011). How should we define health? *BMJ* 343:d4163.**

- WHO: 건강은 "not merely the absence of disease or infirmity". Huber et al.은 이를 "the ability to adapt and to self manage"로 바꾸자고 제안했다.
- 쓰임: "없음(병이 없음, 꺼지지 않음)"이 아니라 "할 수 있음"으로 개념을 다시 정의한 비유. 본문보다는 논의나 발표용.

## D. AI 쪽 목표 — 왜 이 정의가 앞으로의 AI에 맞는가

**Dafoe, Bachrach, Hadfield, Horvitz, Larson, Graepel (2021). Cooperative AI: machines must learn to find common ground. *Nature* 593:33–36.**

- AI를 "deeply social"하게 다시 생각해야 하며, 협동 지능은 다른 AI 연구의 부산물로 저절로 생기지 않는다고 주장한다.
- 쓰임: 미래 AI의 기준이 "해치지 않고 함께 있음"이 아니라 "함께 문제를 풂"이라는 주장의 근거. Dafoe et al. (2020) *Open Problems in Cooperative AI* (arXiv:2012.08630 추정, 미확인)도 함께 볼 것.

참고(검색에서만 확인, 인용 전 원문 확인 필요): "A Co-Evolutionary Theory of Human-AI Coexistence" (arXiv:2604.22227)는 공존을 거버넌스 아래 상호주의적 공진화(conditional mutualism)로 정의한다.

## 논문 문장 초안 (서론 또는 2절, 한국어판)

> 공존은 흔히 함께 존속하는 상태를 뜻한다. 생태학은 종들이 함께 존속하는지로 공존을 판정하고 \citep{chesson2000mechanisms}, 사람-로봇 상호작용 연구에서 공존은 공간만 나누고 과제는 나누지 않는 가장 낮은 단계를 가리킨다. 그러나 갈등 연구는 서로 용인만 하는 수동적 공존과 서로 관계를 맺는 능동적 공존을 나누고 \citep{khaminwa2003coexistence,galtung1964editorial}, 최근 체화 에이전트 연구도 사람 곁에 단지 존재하는 것과 시스템에 이로운 상호작용을 오래 이어 가는 공존을 구분한다 \citep{kuehn2025coexist}. 우리는 뒤쪽을 따라, 생존을 켜져 있음이 아니라 임무를 해낼 수 있음으로 정의하는 관점 \citep{ellison1997survivable}에서 공존을 "함께 살아 있으면서 함께 일할 수 있는 상태"로 정의한다. 이 정의에서는 토큰이 남은 채 과제와 동료를 떠난 에이전트도 공존에 실패한 것이 된다.

## BibTeX 후보

```bibtex
@article{chesson2000mechanisms,
  author  = {Chesson, Peter},
  title   = {Mechanisms of Maintenance of Species Diversity},
  journal = {Annual Review of Ecology and Systematics},
  volume  = {31}, pages = {343--366}, year = {2000}
}
@misc{kuehn2025coexist,
  author = {Kuehn, Hannah and La Delfa, Joseph and Vasco, Miguel and Kragic, Danica and Leite, Iolanda},
  title  = {Humans Coexist, So Must Embodied Artificial Agents},
  year   = {2025}, eprint = {2502.04809}, archivePrefix = {arXiv}
}
@incollection{khaminwa2003coexistence,
  author    = {Khaminwa, Angela Nyawira},
  title     = {Coexistence},
  booktitle = {Beyond Intractability},
  editor    = {Burgess, Guy and Burgess, Heidi},
  publisher = {Conflict Information Consortium, University of Colorado, Boulder},
  year      = {2003},
  url       = {https://www.beyondintractability.org/essay/coexistence}
}
@incollection{kriesberg1998coexistence,
  author    = {Kriesberg, Louis},
  title     = {Coexistence and the Reconciliation of Communal Conflicts},
  booktitle = {The Handbook of Interethnic Coexistence},
  editor    = {Weiner, Eugene},
  publisher = {Continuum}, address = {New York},
  pages     = {182--198}, year = {1998}
}
@article{galtung1964editorial,
  author  = {Galtung, Johan},
  title   = {An Editorial},
  journal = {Journal of Peace Research},
  volume  = {1}, number = {1}, pages = {1--4}, year = {1964}
}
@article{galtung1969violence,
  author  = {Galtung, Johan},
  title   = {Violence, Peace, and Peace Research},
  journal = {Journal of Peace Research},
  volume  = {6}, number = {3}, pages = {167--191}, year = {1969}
}
@article{licklider1960symbiosis,
  author  = {Licklider, J. C. R.},
  title   = {Man-Computer Symbiosis},
  journal = {IRE Transactions on Human Factors in Electronics},
  volume  = {HFE-1}, pages = {4--11}, year = {1960}
}
@techreport{ellison1997survivable,
  author      = {Ellison, R. J. and Fisher, D. A. and Linger, R. C. and Lipson, H. F. and Longstaff, T. and Mead, N. R.},
  title       = {Survivable Network Systems: An Emerging Discipline},
  institution = {Software Engineering Institute, Carnegie Mellon University},
  number      = {CMU/SEI-97-TR-013}, year = {1997}
}
@book{nussbaum2011creating,
  author    = {Nussbaum, Martha C.},
  title     = {Creating Capabilities: The Human Development Approach},
  publisher = {Harvard University Press}, year = {2011}
}
@article{huber2011health,
  author  = {Huber, Machteld and others},
  title   = {How Should We Define Health?},
  journal = {BMJ}, volume = {343}, pages = {d4163}, year = {2011}
}
@article{dafoe2021cooperative,
  author  = {Dafoe, Allan and Bachrach, Yoram and Hadfield, Gillian and Horvitz, Eric and Larson, Kate and Graepel, Thore},
  title   = {Cooperative {AI}: Machines Must Learn to Find Common Ground},
  journal = {Nature}, volume = {593}, number = {7857}, pages = {33--36}, year = {2021}
}
```

## 남은 확인

- Galtung(1964) p. 2 문장, Kriesberg(1998) 원문, GovSim의 지표 이름은 원문을 열어 확인할 것.
- HRI 공존 단계의 대표 문헌 한 편(예: 제조 HRC 분류 리뷰)을 골라 정의 문장을 확인할 것.
- Bar-Tal(2004) *J. Social Issues* 60(2)의 공존 정의(최소 정의인지)는 원문을 구하지 못했다.

## 출처

- https://experts.arizona.edu/en/publications/mechanisms-of-maintenance-of-species-diversity/
- https://arxiv.org/abs/2502.04809
- https://www.beyondintractability.org/essay/coexistence
- https://transcend.org/tms/?p=270554
- https://is.muni.cz/el/fss/podzim2021/CDSn4001/um/Galtung_Violence__Peace__and_Peace_Research.pdf
- https://groups.csail.mit.edu/medg/people/psz/Licklider.html
- https://www.sei.cmu.edu/library/survivable-network-systems-an-emerging-discipline
- Nussbaum (2011) pp. 33–34, ASU 강의 자료 PDF 발췌
- https://www.bmj.com/content/343/bmj.d4163.full
- https://www.nature.com/articles/d41586-021-01170-0
- https://www.mdpi.com/2224-2708/10/3/48 (HRI 공존·협동·협업 단계)
- https://arxiv.org/html/2604.22227
