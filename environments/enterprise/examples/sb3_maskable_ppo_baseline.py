"""Optional MaskablePPO (sb3-contrib) baseline for Sable Harbor environments.

Requires ``pip install './environments/enterprise[rl]'``. Runs locally and emits
the same benchmark JSON summary contract as the tabular baselines.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean


def _make_env(env_kind: str, *, split: str, periods: int, procedural: bool):
    from sable_harbor_env.strategic.unified_gym import UnifiedCompanyEnv
    from sable_harbor_env.tpa.gym_env import TPAExaminationEnv
    from sable_harbor_env.whole_company_gym import WholeCompanyEnv

    if env_kind == "whole_company":
        return WholeCompanyEnv(split=split, periods=periods)
    if env_kind == "unified_company":
        return UnifiedCompanyEnv(split=split, periods=periods, procedural=procedural)
    if env_kind == "tpa":
        return TPAExaminationEnv(
            suite_name="processing_integrity", variant="MESSY", periods=periods
        )
    raise ValueError(f"Unsupported env_kind: {env_kind}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="MaskablePPO baseline for Sable Harbor")
    parser.add_argument(
        "--env", choices=("whole_company", "unified_company", "tpa"), default="whole_company"
    )
    parser.add_argument("--periods", type=int, default=3)
    parser.add_argument("--procedural", action="store_true")
    parser.add_argument("--timesteps", type=int, default=20_000)
    parser.add_argument("--eval-episodes", type=int, default=10)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    from sb3_contrib import MaskablePPO
    from sb3_contrib.common.wrappers import ActionMasker

    def mask_fn(env):
        if hasattr(env, "world") and env.world is not None:
            obs = env.world.observation()
            return obs["action_mask"]
        if hasattr(env, "episode") and env.episode is not None:
            return env.episode.action_mask()
        return [1] * env.action_space.n

    train_env = ActionMasker(
        _make_env(args.env, split="train", periods=args.periods, procedural=args.procedural),
        mask_fn,
    )
    policy_type = "MlpPolicy" if args.env == "whole_company" else "MultiInputPolicy"
    model = MaskablePPO(policy_type, train_env, seed=args.seed, verbose=0)
    model.learn(total_timesteps=args.timesteps)

    eval_env = ActionMasker(
        _make_env(args.env, split="test", periods=args.periods, procedural=args.procedural),
        mask_fn,
    )
    returns: list[float] = []
    successes: list[bool] = []
    for idx in range(args.eval_episodes):
        obs, _ = eval_env.reset(seed=5000 + idx)
        done = False
        ep_ret = 0.0
        while not done:
            action, _ = model.predict(obs, action_masks=mask_fn(eval_env.env), deterministic=True)
            obs, reward, terminated, truncated, _ = eval_env.step(int(action))
            ep_ret += float(reward)
            done = bool(terminated or truncated)
        returns.append(ep_ret)
        inner = eval_env.env
        grade = inner.world.grade() if hasattr(inner, "world") else inner.episode.grade()
        successes.append(bool(grade["success"]))

    report = {
        "algorithm": "MaskablePPO",
        "env": args.env,
        "periods": args.periods,
        "procedural": args.procedural,
        "timesteps": args.timesteps,
        "seed": args.seed,
        "eval_episodes": args.eval_episodes,
        "success_rate": round(mean(successes), 4),
        "mean_return": round(mean(returns), 4),
    }
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
