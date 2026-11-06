import TableScroll from "../components/TableScroll";
import { STEP_ORDER, stepLabel } from "../components/Timeline";
import "./MethodPage.css";

const STEPS = STEP_ORDER.map((key) => ({ key, label: stepLabel(key) }));

const NODE_X = 92;
const NODE_W = 200;
const NODE_H = 40;
const GAP = 64;
const TOP = 12;
// Two loops go back to "Searching sources". The gap loop is at the left. The verify loop is at the right.
const GAP_LOOP_X = 76;
const VERIFY_LOOP_X = 308;

function nodeY(i: number): number {
  return TOP + i * GAP;
}

function nodeMid(i: number): number {
  return nodeY(i) + NODE_H / 2;
}

function StepDiagram() {
  const names = STEPS.map((s) => s.label);
  const label =
    `Steps of the agent: ${names.join(", then ")}. ` +
    "After Checking for gaps, the agent can go back to Searching sources when facts are missing. " +
    `After ${stepLabel("verify")}, the agent can go back to Searching sources when a claim is not supported.`;
  const midX = NODE_X + NODE_W / 2;
  const right = NODE_X + NODE_W;
  const research = STEP_ORDER.indexOf("research");
  const gaps = STEP_ORDER.indexOf("gaps");
  const verify = STEP_ORDER.indexOf("verify");
  const researchY = nodeMid(research);
  const gapsY = nodeMid(gaps);
  const verifyY = nodeMid(verify);
  const gapNoteY = (researchY + gapsY) / 2;
  const verifyNoteY = (researchY + verifyY) / 2;
  return (
    <svg
      className="method-flow"
      viewBox="0 0 398 372"
      role="img"
      aria-label={label}
      xmlns="http://www.w3.org/2000/svg"
    >
      {STEPS.slice(0, -1).map((step, i) => (
        <g key={`link-${step.key}`}>
          <line
            className="method-flow__link"
            x1={midX}
            y1={nodeY(i) + NODE_H}
            x2={midX}
            y2={nodeY(i + 1) - 6}
          />
          <path
            className="method-flow__head"
            d={`M ${midX - 5} ${nodeY(i + 1) - 8} L ${midX + 5} ${nodeY(i + 1) - 8} L ${midX} ${nodeY(i + 1) - 1} Z`}
          />
        </g>
      ))}
      <path
        className="method-flow__loop"
        d={`M ${NODE_X} ${gapsY} H ${GAP_LOOP_X} V ${researchY} H ${NODE_X - 8}`}
      />
      <path
        className="method-flow__head"
        d={`M ${NODE_X - 9} ${researchY - 5} L ${NODE_X - 9} ${researchY + 5} L ${NODE_X - 1} ${researchY} Z`}
      />
      <text className="method-flow__note" x={GAP_LOOP_X - 8} y={gapNoteY - 4} textAnchor="end">
        Facts
      </text>
      <text className="method-flow__note" x={GAP_LOOP_X - 8} y={gapNoteY + 14} textAnchor="end">
        missing
      </text>
      <path
        className="method-flow__loop"
        d={`M ${right} ${verifyY} H ${VERIFY_LOOP_X} V ${researchY} H ${right + 8}`}
      />
      <path
        className="method-flow__head"
        d={`M ${right + 9} ${researchY - 5} L ${right + 9} ${researchY + 5} L ${right + 1} ${researchY} Z`}
      />
      <text className="method-flow__note" x={VERIFY_LOOP_X + 10} y={verifyNoteY - 4}>
        Claim not
      </text>
      <text className="method-flow__note" x={VERIFY_LOOP_X + 10} y={verifyNoteY + 14}>
        supported
      </text>
      {STEPS.map((step, i) => (
        <g key={step.key}>
          <rect
            className={`method-flow__node${step.key === "verify" ? " method-flow__node--verify" : ""}`}
            x={NODE_X}
            y={nodeY(i)}
            width={NODE_W}
            height={NODE_H}
            rx={10}
          />
          <text className="method-flow__label" x={NODE_X + 12} y={nodeY(i) + NODE_H / 2 + 5}>
            {step.label}
          </text>
        </g>
      ))}
    </svg>
  );
}

export default function MethodPage() {
  return (
    <div className="page method">
      <div className="page-head prose">
        <h1>Method</h1>
        <p className="lead">
          This page tells how the agent works, how we compare it with simpler systems, and what the
          results can and cannot show.
        </p>
      </div>

      <div className="sheet prose">
        <section aria-labelledby="method-agent">
          <h2 id="method-agent">How the agent works</h2>
          <p>
            The agent answers a question in six steps. It checks its own claims before it gives the
            answer. The step that checks the claims makes this agent different from the simpler
            systems below.
          </p>
          <StepDiagram />
          <ol>
            <li>
              Plan. The agent writes search queries. Quick mode writes 2. Standard mode writes 3.
              Deep mode writes 4. A benchmark run uses the standard settings, so it writes 3 at most.
            </li>
            <li>
              Research. One worker runs each query. The workers run at the same time. They search,
              read pages, and save passages in an evidence store. Deep mode keeps more passages: 8
              instead of 5.
            </li>
            <li>
              Gaps. The agent checks if the passages answer the question. If they do not, it writes
              new queries and searches again. Quick mode does not do this. Standard mode and Deep
              mode can do it 2 extra times.
            </li>
            <li>
              Write. The agent writes the answer as short claims. Each claim cites passages. The
              agent can cite only passages that are in the evidence store.
            </li>
            <li>
              Verify. A reviewer check gives each claim a label: supported, not supported, or contradicted.
              A second check compares the passages with each other to find conflicts.
            </li>
            <li>
              Done. If all claims are supported, the agent gives the answer. If a claim is not
              supported, the agent searches again, 2 times at most. If the claim is still not
              supported, the agent removes it. If too few claims stay, the agent abstains. It says
              that the evidence is not enough.
            </li>
          </ol>
        </section>

        <section aria-labelledby="method-baselines">
          <h2 id="method-baselines">Baselines</h2>
          <p>
            We compare the agent with simpler systems. All systems use the same model and the same
            sources. The agent uses more LLM calls: about 5 for each question, against 1 to 2 for
            the baselines. The Cost table of each run shows the LLM calls of each system.
          </p>
          <TableScroll label="What the systems do">
            <table className="method-table">
              <thead>
                <tr>
                  <th scope="col">System</th>
                  <th scope="col">What it does</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Single pass</td>
                  <td>Searches once and writes once.</td>
                </tr>
                <tr>
                  <td>Agentic RAG</td>
                  <td>
                    The model decides when to search. It rewrites queries, grades passages, and
                    searches again, 3 rounds at most. It does not check claims. It does not abstain in
                    a loop.
                  </td>
                </tr>
                <tr>
                  <td>Agent without verification</td>
                  <td>
                    The full agent with the verify step turned off. This shows what the verify step
                    adds. We use it on the injected-contradiction set.
                  </td>
                </tr>
                <tr>
                  <td>Agent</td>
                  <td>The full design in the steps above.</td>
                </tr>
              </tbody>
            </table>
          </TableScroll>
        </section>

        <section aria-labelledby="method-datasets">
          <h2 id="method-datasets">Datasets</h2>
          <ul>
            <li>FEVER. Claim verification with human-labeled evidence.</li>
            <li>HotpotQA. Questions that need two or more facts.</li>
            <li>SQuAD 2.0. It has questions with no answer. We use them to test abstention.</li>
            <li>
              Injected-contradiction set. It is small. We made it by editing copies of real
              passages.
            </li>
          </ul>
          <p>
            Each dataset has a dev split and a test split. We tune prompts and thresholds on dev
            only. Then we freeze them and run test once. The subsets are nested (50, 100, and 150
            questions) and use fixed seeds. Live search on the Ask page is a demo. We do not score
            it.
          </p>
        </section>

        <section aria-labelledby="method-metrics">
          <h2 id="method-metrics">Metrics</h2>
          <TableScroll label="Metrics and data">
            <table className="method-table">
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  <th scope="col">Data</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Answer accuracy (exact match, F1)</td>
                  <td>HotpotQA, SQuAD 2.0</td>
                </tr>
                <tr>
                  <td>Claim support precision and recall</td>
                  <td>FEVER</td>
                </tr>
                <tr>
                  <td>Verifier agreement with human labels (Cohen&rsquo;s kappa)</td>
                  <td>FEVER</td>
                </tr>
                <tr>
                  <td>Contradiction detection rate</td>
                  <td>Injected-contradiction set</td>
                </tr>
                <tr>
                  <td>Correct and wrong abstention rate</td>
                  <td>SQuAD 2.0 questions with no answer</td>
                </tr>
                <tr>
                  <td>Hallucination rate (share of unsupported claims)</td>
                  <td>All runs</td>
                </tr>
                <tr>
                  <td>LLM calls and time</td>
                  <td>All runs</td>
                </tr>
              </tbody>
            </table>
          </TableScroll>
          <p>
            All systems answer the same questions. We use a paired bootstrap and report 95%
            confidence intervals.
          </p>
        </section>

        <section aria-labelledby="method-limits">
          <h2 id="method-limits">Limits</h2>
          <ul>
            <li>
              We use free-tier models. The agent runs on Groq gpt-oss models. The judge is a Gemini
              flash-lite model. Free tiers have daily limits, and the limits can change.
            </li>
            <li>The judge is a model. It can be wrong. We tested it on a small, easy check only.</li>
            <li>
              The sample is small. The dev runs have 10 questions each. The confidence intervals are
              wide. Test runs come later.
            </li>
            <li>The agent searches Wikipedia and the web only. It has no other sources.</li>
            <li>Dev results are for tuning. They are not final results.</li>
            <li>
              The systems do not use the same number of LLM calls. The agent uses about 5 for each
              question. The baselines use 1 to 2. Some of the difference in results can come from
              these extra calls.
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
}
