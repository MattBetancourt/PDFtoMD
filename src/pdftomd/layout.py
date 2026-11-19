"""Spatial reconstruction of extracted page content: row-major grouping and two-column prose detection."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence


def group_items_rows_row_major(
    items: list[dict[str, Any]],
    tolerance_ratio: float = 0.4,
) -> list[list[dict[str, Any]]]:
    """Group items into horizontal rows based on vertical overlap and sort each row left-to-right.

    Iterates through vertically sorted positioned items, clustering them into horizontal row
    buckets when vertical overlap or centroid alignment falls within the vertical coordinate
    tolerance ratio, and sorting each row bucket in ascending horizontal order (x0).

    Args:
        items: Sequence of positioned block/span items, each containing a 'bbox' key (x0, y0, x1, y1).
        tolerance_ratio: Vertical coordinate overlap/tolerance ratio in points for clustering
            items into the same row bucket.

    Returns:
        list[list[dict[str, Any]]]: Grouped into horizontal row buckets, with items within each
        bucket sorted left-to-right.
    """
    if not items:
        return []

    # Filter/sort items by vertical position first
    sorted_by_y = sorted(items, key=lambda b: (b["bbox"][1], b["bbox"][0]))
    rows: list[list[dict[str, Any]]] = []

    for item in sorted_by_y:
        y0, y1 = item["bbox"][1], item["bbox"][3]
        height = max(1.0, y1 - y0)
        cy = (y0 + y1) / 2.0

        matched_row: list[dict[str, Any]] | None = None
        for row in rows:
            # Check vertical overlap with items in row
            row_y0 = min(b["bbox"][1] for b in row)
            row_y1 = max(b["bbox"][3] for b in row)
            row_h = max(1.0, row_y1 - row_y0)
            row_cy = sum((b["bbox"][1] + b["bbox"][3]) / 2.0 for b in row) / len(row)

            vertical_overlap = max(0.0, min(y1, row_y1) - max(y0, row_y0))
            min_h = min(height, row_h)
            max_h = max(height, row_h)

            if max_h > 2.5 * min_h:
                continue

            if vertical_overlap >= tolerance_ratio * min_h or abs(cy - row_cy) <= max(
                2.0, 0.3 * min_h
            ):
                matched_row = row
                break

        if matched_row is not None:
            matched_row.append(item)
        else:
            rows.append([item])

    for row in rows:
        row.sort(key=lambda b: b["bbox"][0])
    return rows


def sort_items_row_major(
    items: list[dict[str, Any]],
    tolerance_ratio: float = 0.4,
) -> list[dict[str, Any]]:
    """Group items into horizontal rows based on vertical overlap and return flattened list sorted left-to-right.

    Args:
        items: Sequence of positioned block/span items, each containing a 'bbox' key (x0, y0, x1, y1).
        tolerance_ratio: Vertical coordinate overlap/tolerance ratio for clustering items into rows.

    Returns:
        list[dict[str, Any]]: Flattened list of items sorted in row-major reading order
        (top-to-bottom rows, left-to-right within rows).
    """
    rows = group_items_rows_row_major(items, tolerance_ratio=tolerance_ratio)
    result: list[dict[str, Any]] = []
    for row in rows:
        result.extend(row)
    return result


def is_two_column_prose(
    bboxes: Sequence[tuple[float, float, float, float]],
    page_width: float = 612.0,
    *,
    min_per_side: int = 2,
) -> bool:
    """Detect whether bounding boxes form two vertically overlapping prose columns."""
    if not bboxes or page_width <= 0:
        return False
    mid_x = page_width / 2.0
    min_w = page_width * 0.25
    left_cands = [
        b for b in bboxes if (b[0] + b[2]) / 2.0 < mid_x and (b[2] - b[0]) >= min_w
    ]
    right_cands = [
        b for b in bboxes if (b[0] + b[2]) / 2.0 >= mid_x and (b[2] - b[0]) >= min_w
    ]
    if len(left_cands) < min_per_side or len(right_cands) < min_per_side:
        return False
    return any(
        max(l_box[1], r_box[1]) < min(l_box[3], r_box[3])
        for l_box in left_cands
        for r_box in right_cands
    )


__all__ = [
    "group_items_rows_row_major",
    "is_two_column_prose",
    "sort_items_row_major",
]
