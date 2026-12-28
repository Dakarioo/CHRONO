"""Minimisation methods. They only find local minima and never claim more.

``minimise_curvature`` solves a sequence of convex problems. ``minimise_with_metric`` handles the
lap time, whose derivative jumps and whose unknowns are strongly coupled by the curvature.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import lsq_linear

from chrono.core.errors import ConvergenceError
from chrono.optimization.objectives import Objective, SquaredCurvature
from chrono.optimization.problem import TrajectoryProblem
from chrono.tracks.geometry import FloatArray

#: Share of the mean curvature metric added to every direction, for the ones it ignores.
_DAMPING = 1e-3
#: Number of past steps kept by the quasi-Newton approximation.
_MEMORY = 40
#: Largest displacement (m) of the first step after a start or a restart.
_FIRST_STEP_M = 1.0


@dataclass(slots=True)
class Search:
    """Progress of one minimisation."""

    unknowns: FloatArray
    value: float
    #: Best value known after each evaluation of the objective.
    history: list[float] = field(default_factory=list)
    converged: bool = False
    #: Reason of the end, in French: it is displayed.
    message: str = ""

    @property
    def evaluations(self) -> int:
        return len(self.history)


def minimise_curvature(
    problem: TrajectoryProblem,
    start: FloatArray | None = None,
    *,
    max_iterations: int = 60,
    tolerance_m: float = 1e-3,
) -> Search:
    """Minimise ``∫ κ² ds`` within the track limits.

    The curvature is not linear in the unknowns, so the whole problem is not convex. At each
    iteration it is linearised around the current trajectory: what remains is a bounded linear least
    squares problem, which is convex and solved exactly. The step is halved until the true
    objective decreases. The search ends when no unknown moves by more than ``tolerance_m``.
    """
    objective = SquaredCurvature(problem)
    current = problem.clip(np.zeros(problem.size) if start is None else start)
    value = objective(current)[0]
    search = Search(current, value, [value], message="budget d'itérations épuisé")
    for _ in range(max_iterations):
        path = problem.geometry(current)
        length = path.segment_length
        weight = np.sqrt(0.5 * (length + np.roll(length, 1)))
        matrix = problem.curvature_jacobian(path).toarray() * weight[:, None]
        target = matrix @ current - weight * path.curvature
        solution = problem.clip(lsq_linear(matrix, target, bounds=problem.bounds, tol=1e-12).x)
        step = solution - current
        for _ in range(20):
            trial = objective(current + step)[0]
            search.history.append(min(trial, value))
            if trial <= value:
                break
            step = 0.5 * step
        else:
            search.message, search.converged = "plus aucune baisse possible", True
            break
        current, value = current + step, trial
        search.unknowns, search.value = current, value
        if np.abs(step).max() < tolerance_m:
            search.message, search.converged = f"déplacement inférieur à {tolerance_m} m", True
            break
    return search


def minimise_with_metric(
    objective: Objective,
    problem: TrajectoryProblem,
    start: FloatArray,
    *,
    max_evaluations: int,
    tolerance: float = 1e-3,
) -> Search:
    """Minimise a function of the curvature with bounded quasi-Newton steps.

    A step ``d`` minimises the model ``g·d + d·B d / 2`` within the track limits. ``B`` starts from
    ``β Jᵀ W J``, with ``J`` the derivatives of the curvature: moving one unknown alone, which bends
    the trajectory sharply, costs more than a smooth shift. The BFGS formula then adds what the past
    steps reveal. ``β`` acts as the inverse of a trust radius: it decreases when the model predicts
    well and increases when a step fails, in which case the step is refused.

    The derivative of the lap time jumps, so a search can stall before a minimum. It is restarted
    from the best point with a new metric until a restart gains less than ``tolerance``.
    """
    value, gradient = objective(start)
    search = Search(np.array(start), value, [value], message="budget d'évaluations épuisé")
    previous = math.inf
    while search.evaluations < max_evaluations:
        gradient = _descend(objective, problem, search, gradient, max_evaluations, tolerance)
        if previous - search.value < tolerance and search.evaluations < max_evaluations:
            search.converged = True
            search.message = f"gain inférieur à {tolerance} {objective.unit} après redémarrage"
            break
        previous = search.value
    return search


def _descend(
    objective: Objective,
    problem: TrajectoryProblem,
    search: Search,
    gradient: FloatArray,
    max_evaluations: int,
    tolerance: float,
) -> FloatArray:
    """Improve ``search`` in place until the model promises too little; return the last gradient."""
    low, high = problem.bounds
    steps: list[tuple[FloatArray, FloatArray]] = []
    beta = 0.0
    while search.evaluations < max_evaluations:
        current = search.unknowns
        path = problem.geometry(current)
        scaled = (
            problem.curvature_jacobian(path).multiply(np.sqrt(path.segment_length)[:, None]).tocsr()
        )
        metric = np.asarray((scaled.T @ scaled).toarray(), dtype=np.float64)
        metric += _DAMPING * np.trace(metric) / problem.size * np.eye(problem.size)
        if beta == 0.0:
            first = minimise_quadratic(metric, gradient, low - current, high - current)
            beta = max(float(np.abs(first).max()) / _FIRST_STEP_M, 1e-12)
        hessian = _with_past_steps(beta * metric, steps[-_MEMORY:])
        step = minimise_quadratic(hessian, gradient, low - current, high - current)
        predicted = -float(gradient @ step + 0.5 * step @ hessian @ step)
        if predicted < 0.01 * tolerance:
            break
        trial, trial_gradient = objective(problem.clip(current + step))
        ratio = (search.value - trial) / predicted
        search.history.append(min(trial, search.value))
        if ratio > 1e-4:
            steps.append((step, trial_gradient - gradient))
            search.unknowns = problem.clip(current + step)
            search.value, gradient = trial, trial_gradient
            beta *= 0.5 if ratio > 0.75 else 2.0 if ratio < 0.25 else 1.0
        else:
            beta *= 4.0
    return gradient


def _with_past_steps(hessian: FloatArray, steps: list[tuple[FloatArray, FloatArray]]) -> FloatArray:
    """BFGS updates, with Powell's damping that keeps the matrix positive definite."""
    for step, change in steps:
        image = hessian @ step
        curvature = float(step @ image)
        product = float(step @ change)
        if product < 0.2 * curvature:
            share = 0.8 * curvature / (curvature - product)
            change = share * change + (1.0 - share) * image
            product = float(step @ change)
        hessian = hessian + np.outer(change, change) / product - np.outer(image, image) / curvature
    return hessian


def minimise_quadratic(
    hessian: FloatArray, gradient: FloatArray, low: FloatArray, high: FloatArray
) -> FloatArray:
    """Minimise ``g·d + d·H d / 2`` for ``low <= d <= high``, with ``H`` positive definite.

    Primal-dual active set method: guess which bounds are reached, solve the free unknowns, then
    correct the guess from the sign of the multipliers. If the guesses start to cycle, the problem
    goes to the slower but guaranteed solver of SciPy.
    """
    scale = float(np.trace(hessian)) / len(gradient)
    solution = np.clip(np.zeros(len(gradient)), low, high)
    multiplier = np.zeros(len(gradient))
    seen: set[bytes] = set()
    while True:
        at_low = multiplier - scale * (solution - low) > 0.0
        at_high = -multiplier - scale * (high - solution) > 0.0
        key = np.packbits(np.concatenate([at_low, at_high])).tobytes()
        if key in seen:
            break
        seen.add(key)
        free = ~(at_low | at_high)
        solution = np.where(at_low, low, np.where(at_high, high, 0.0))
        if free.any():
            right = -gradient[free] - hessian[np.ix_(free, ~free)] @ solution[~free]
            solution[free] = cho_solve(cho_factor(hessian[np.ix_(free, free)]), right)
        multiplier = np.where(free, 0.0, gradient + hessian @ solution)
        # Solved when the free unknowns are within the bounds and the multipliers push outwards.
        tolerance = 1e-12 * max(1.0, float(np.abs(solution).max()))
        if (
            (solution >= low - tolerance).all()
            and (solution <= high + tolerance).all()
            and (multiplier[at_low] >= 0.0).all()
            and (multiplier[at_high] <= 0.0).all()
        ):
            return np.asarray(np.clip(solution, low, high), dtype=np.float64)
    factor = np.linalg.cholesky(hessian)
    width = np.maximum(high - low, 1e-12)
    result = lsq_linear(
        factor.T, -np.linalg.solve(factor, gradient), bounds=(low, low + width), method="bvls"
    )
    if not result.success:
        raise ConvergenceError("le sous-problème quadratique n'a pas convergé")
    return np.asarray(np.clip(result.x, low, high), dtype=np.float64)
