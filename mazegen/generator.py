import random
from collections import deque
from typing import TypedDict


class MazeConfig(TypedDict):
    width: int
    height: int
    start: tuple[int, int]
    finish: tuple[int, int]
    seed: int | None
    perfect: bool


class MazeGenerator:
    NORTH, EAST, SOUTH, WEST = 1, 2, 4, 8

    OPPOSITE = {NORTH: SOUTH, SOUTH: NORTH, WEST: EAST, EAST: WEST}

    NEIGHBORS = [(0, -1), (1, 0), (0, 1), (-1, 0)]

    DIRECTIONS = {(0, -1): NORTH, (1, 0): EAST, (0, 1): SOUTH, (-1, 0): WEST}

    def __init__(self, config: MazeConfig):
        """Create an uncarved maze from a configuration dictionary.

        config -- mapping with "width", "height", "start", "finish",
            "seed" and "perfect". "start" and "finish" are (x, y) cells.
            "seed" may be None.

        Every cell starts fully closed (value 15). Raise ValueError when
        the size or the entrance and exit are invalid.
        """
        self.width = config["width"]
        self.height = config["height"]
        self.start = config["start"]
        self.finish = config["finish"]
        self.seed = config["seed"]
        self.perfect = config["perfect"]

        self.validate_input()

        self.rng = random.Random(self.seed)
        self.maze = [[15] * self.width for _ in range(self.height)]

        self.visited: set[tuple[int, int]] = set()
        self.tree_edges: set[tuple[tuple[int, int], ...]] = set()
        self.pattern: set[tuple[int, int]] = set()

    def validate_input(self) -> None:
        """Raise ValueError for an invalid size, entrance or exit.

        Width and height must be positive. The entrance and the exit must
        lie inside the maze and must be different cells.
        """
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Invalid dimentions")

        if not (
            0 <= self.start[0] < self.width
            and 0 <= self.start[1] < self.height
        ):
            raise ValueError("Invalid start coordinates")

        if not (
            0 <= self.finish[0] < self.width
            and 0 <= self.finish[1] < self.height
        ):
            raise ValueError("Invalid finish coordinates")

        if self.start == self.finish:
            raise ValueError("Start and finish must be different")

    def open_between(self, x: int, y: int, nx: int, ny: int) -> None:
        """Open the wall shared by two orthogonally adjacent cells.

        Clear the wall bit on both (x, y) and (nx, ny). Do nothing when
        the cells are not north, east, south or west neighbours.
        """
        dx = nx - x
        dy = ny - y
        if (dx, dy) not in self.NEIGHBORS:
            return
        direction = self.DIRECTIONS[(dx, dy)]
        opposite = self.OPPOSITE[direction]
        self.maze[y][x] &= ~direction
        self.maze[ny][nx] &= ~opposite

    def close_between(self, x: int, y: int, nx: int, ny: int) -> None:
        """Close the wall shared by two orthogonally adjacent cells.

        Set the wall bit on both (x, y) and (nx, ny). Do nothing when
        the cells are not orthogonal neighbours.
        """
        dx = nx - x
        dy = ny - y
        if (dx, dy) not in self.NEIGHBORS:
            return
        direction = self.DIRECTIONS[(dx, dy)]
        opposite = self.OPPOSITE[direction]
        self.maze[y][x] |= direction
        self.maze[ny][nx] |= opposite

    def is_open(self, x: int, y: int, nx: int, ny: int) -> bool:
        """Return whether both cells encode their shared wall as open.

        Return False when either cell lies outside the maze or the cells
        are not orthogonal neighbours.
        """
        if not (
            (0 <= x < self.width)
            and (0 <= nx < self.width)
            and (0 <= y < self.height)
            and (0 <= ny < self.height)
        ):
            return False
        dx = nx - x
        dy = ny - y
        if (dx, dy) not in self.NEIGHBORS:
            return False
        direction = self.DIRECTIONS[(dx, dy)]
        opposite = self.OPPOSITE[direction]
        return (
            self.maze[y][x] & direction == 0
            and self.maze[ny][nx] & opposite == 0
        )

    def is_open_3x3(self, x: int, y: int) -> bool:
        """Return whether (x, y) is the centre of an open 3x3 area.

        The centre cell must have every wall open, and each of the eight
        surrounding cells must have no closed wall except toward the
        centre. Return False for a cell on the outer edge.
        """
        if not (0 < x < self.width - 1 and 0 < y < self.height - 1):
            return False
        if self.maze[y][x] != 0:
            return False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                cell = self.maze[y + dy][x + dx]
                dir_x = (dx, 0)
                dir_y = (0, dy)
                for shift, bit in self.DIRECTIONS.items():
                    if shift in (dir_x, dir_y):
                        continue
                    if cell & bit:
                        return False
        return True

    def makes_room(self, x: int, y: int, nx: int, ny: int) -> bool:
        """Return whether the passage is free of an open 3x3 area.

        Inspect the cells around (x, y) and (nx, ny) after the passage
        has already been opened. Return False when a 3x3 opening is
        present, so the caller can close the passage again.
        """
        start_x = max(min(x - 1, nx - 1), 0)
        start_y = max(min(y - 1, ny - 1), 0)
        end_x = min(max(x + 1, nx + 1), self.width)
        end_y = min(max(y + 1, ny + 1), self.height)

        for dy in range(start_y, end_y + 1):
            for dx in range(start_x, end_x + 1):
                if self.is_open_3x3(dx, dy):
                    return False
        return True

    @staticmethod
    def _get_pattern_candidate(x: int, y: int) -> set[tuple[int, int]]:
        """Return the cells of a 7 by 5 "42" glyph.

        (x, y) is the top-left corner of the glyph. Include only the
        cells marked "#" in the pattern.
        """
        digits = ["#...###", "#.....#", "###.###", "..#.#..", "..#.###"]

        candidate = set()

        for dy, row in enumerate(digits):
            for dx, cell in enumerate(row):
                if cell == "#":
                    candidate.add((x + dx, y + dy))

        return candidate

    def place_pattern(self) -> None:
        """Place a fully closed "42" glyph, preferring the maze centre.

        Keep the glyph off the entrance and the exit. In a perfect maze,
        also keep it off the four corners and the centre cell. If the
        maze is smaller than 9 by 7, or every position overlaps a
        protected cell, print an error and leave the pattern empty.
        """
        if self.width >= 9 and self.height >= 7:
            protected_cells = {
                self.start,
                self.finish,
            }

            if self.perfect:
                protected_cells.update(
                    {
                        (0, 0),
                        (self.width - 1, 0),
                        (0, self.height - 1),
                        (self.width - 1, self.height - 1),
                        (self.width // 2, self.height // 2),
                    }
                )

            center_x = (self.width - 7) // 2  # for make it in center
            center_y = (self.height - 5) // 2
            max_r = max(
                center_x - 1,
                center_y - 1,
                (self.width - 7) - center_x,
                (self.height - 5) - center_y,
            )

            candidate = self._get_pattern_candidate(center_x, center_y)
            if not (candidate & protected_cells):
                self.pattern = candidate
                return

            for radius in range(1, max_r + 1):
                for dy in range(-radius, radius + 1):
                    for dx in range(-radius, radius + 1):
                        if max(abs(dx), abs(dy)) != radius:
                            continue
                        x = center_x + dx
                        y = center_y + dy
                        if x not in range(1, self.width - 7) or y not in range(
                            1, self.height - 5
                        ):
                            continue

                        candidate = self._get_pattern_candidate(
                            center_x + dx, center_y + dy
                        )
                        if candidate & protected_cells:
                            continue
                        self.pattern = candidate
                        return
            print(
                "Error: pattern 42 overlaps protected cells ",
                "(start, finish, corners etc.)",
            )
        else:
            print("Error: maze is too small for pattern 42")

        self.pattern = set()

    def cut_maze(self, origin_cell: tuple[int, int]) -> None:
        """Carve a perfect maze by iterative randomized depth-first search.

        Start at origin_cell and open one passage into each unvisited cell
        that can be reached. Never enter a pattern cell or a cell outside
        the maze. Record each carved passage in tree_edges.
        """
        stack: list[tuple[int, int]] = [origin_cell]
        self.visited.add(origin_cell)

        while stack:
            x, y = stack[-1]
            neighbors = list(self.NEIGHBORS)
            self.rng.shuffle(neighbors)
            carved = False

            for dx, dy in neighbors:
                nx, ny = x + dx, y + dy
                neighbor = (nx, ny)

                if not (0 <= nx < self.width and 0 <= ny < self.height):
                    continue
                if neighbor in self.visited or neighbor in self.pattern:
                    continue

                self.open_between(x, y, nx, ny)
                self.tree_edges.add(tuple(sorted(((x, y), neighbor))))
                self.visited.add(neighbor)
                stack.append(neighbor)
                carved = True
                break

            if not carved:
                stack.pop()

    def generate(self) -> list[list[int]]:
        """Place the "42", carve the maze and return the wall grid.

        When perfect is false, also open one extra wall at each dead end
        that can be opened without creating a 3x3 area.
        """
        self.place_pattern()
        self.cut_maze(self.start)

        if not self.perfect:
            self.open_dead_ends()

        return self.maze

    def open_dead_end(self, x: int, y: int) -> None:
        """Open one random closed wall of the dead end at (x, y).

        Do nothing for a pattern cell.
        Undo an opening that creates a 3x3 area.
        """
        if (x, y) in self.pattern or self.maze[y][x] not in (14, 13, 11, 7):
            return

        candidates: list[tuple[int, int, int, int]] = []

        for neighbor in self.NEIGHBORS:
            dx, dy = neighbor
            nx = x + dx
            ny = y + dy
            if (
                (nx, ny) in self.pattern
                or not (0 <= nx < self.width)
                or not (0 <= ny < self.height)
            ):
                continue
            if not self.is_open(x, y, nx, ny):
                candidates.append((x, y, nx, ny))

        self.rng.shuffle(candidates)

        for candidate in candidates:
            self.open_between(*candidate)
            if self.makes_room(*candidate):
                return
            self.close_between(*candidate)

    def open_dead_ends(self) -> None:
        """Open one extra wall at every current dead end.

        Collect the dead ends before opening any wall. Skip a cell that
        an earlier opening has already stopped being a dead end.
        """
        dead_ends: list[tuple[int, int]] = []

        for y, row in enumerate(self.maze):
            for x, cell in enumerate(row):
                if cell in (14, 13, 11, 7):
                    dead_ends.append((x, y))

        for dead_end in dead_ends:
            self.open_dead_end(*dead_end)

    def convert_to_hex(self) -> list[str]:
        """Return one string per row of uppercase hexadecimal wall digits.

        Each character is one cell. A set bit means a closed wall: 1
        north, 2 east, 4 south, 8 west.
        """
        result = []

        for y in range(self.height):
            row = ""
            for x in range(self.width):
                row += format(self.maze[y][x], "X")
            result.append(row)
        return result

    def bfs(self) -> list[tuple[int, int]] | None:
        """Return the shortest open path from the entrance to the exit.

        The path is a list of (x, y) cells with the entrance first.
        Return None when the exit cannot be reached.
        """
        start = self.start
        finish = self.finish
        if start == finish:
            return [start]
        queue = deque([start])
        visited_BFS = {start}

        parent = {}
        while queue:
            x, y = queue.popleft()
            if (x, y) == finish:
                break
            for dx, dy in self.DIRECTIONS:
                nx = x + dx
                ny = y + dy

                neighbor = (nx, ny)

                if not (0 <= nx < self.width and 0 <= ny < self.height):
                    continue
                if neighbor in visited_BFS:
                    continue
                if not self.is_open(x, y, nx, ny):
                    continue
                visited_BFS.add(neighbor)
                parent[neighbor] = (x, y)

                queue.append(neighbor)

        if finish not in visited_BFS:
            return None

        path = []
        current = finish

        while current != start:
            path.append(current)
            current = parent[current]

        path.append(start)
        path.reverse()

        return path

    def path_todirections(self, path: list[tuple[int, int]]) -> str:
        """Return the N, E, S and W steps along path.

        Consecutive cells must be orthogonal neighbours. Return an empty
        string when path contains fewer than two cells.
        """
        directions = {(0, -1): "N", (1, 0): "E", (0, 1): "S", (-1, 0): "W"}
        result = ""
        for i in range(len(path) - 1):
            x1, y1 = path[i]
            x2, y2 = path[i + 1]
            dx = x2 - x1
            dy = y2 - y1
            result += directions[(dx, dy)]
        return result
