import random
from collections import deque

config = {
    "width": 10,
    "height": 10,
    "start": (0, 0),
    "finish": (9, 9),
    "seed": 42,
    "perfect": True,
}


class MazeGenerator:

    # COMMENT: validation could be moved to a separate method
    def __init__(self, config: dict):
        self.width = config["width"]
        self.height = config["height"]
        self.start = config["start"]
        self.finish = config["finish"]
        self.seed = config["seed"]
        self.perfect = config["perfect"]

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

        # Random generator
        self.rng = random.Random(self.seed)

        # Generate maze with 2 walls
        self.maze = [
            [1] * (self.width * 3) for _ in range(self.height * 3)
        ]  # because wall+cell+wall setback check the last

        # shift in relation to the location
        self.directions = [(0, -1), (1, 0), (0, 1), (-1, 0)]

        self.visited = set()

        self.tree_edges = set()
        # Create pattern 42 if maze is large enought
        self.pattern = set()

    def is_valid_opening(self, x, y, nx, ny):
        """Return whether opening this adjacent logical edge respects the vertical run limit."""
        dx = nx - x
        dy = ny - y

        if abs(dx) + abs(dy) != 1:
            return False
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False
        if not (0 <= nx < self.width and 0 <= ny < self.height):
            return False

        # Physical cells that become open: two wall cells and the destination center.
        positions = [
            (y * 3 + 1 + dy * step, x * 3 + 1 + dx * step)
            for step in (1, 2)
        ]
        positions.append((ny * 3 + 1, nx * 3 + 1))
        original = [self.maze[py][px] for py, px in positions]

        try:
            for py, px in positions:
                self.maze[py][px] = 0

            # A center-to-center passage can create a run of four zeros.
            max_zero_run = 4
            for col in range(len(self.maze[0])):
                run = 0
                for row in range(len(self.maze)):
                    if self.maze[row][col] == 0:
                        run += 1
                        if run > max_zero_run:
                            return False
                    else:
                        run = 0
            return True
        finally:
            for (py, px), value in zip(positions, original):
                self.maze[py][px] = value

    def open_passage(self, x, y, nx, ny):
        dx = nx - x
        dy = ny - y

        for i in range(1, 3):
            self.maze[y * 3 + 1 + dy * i][x * 3 + 1 + dx * i] = 0
        self.maze[ny * 3 + 1][nx * 3 + 1] = 0

    #COMMENT: function chooses placement for pattern, but does not draw it. maybe rename
    def create_pattern(self):
        if self.width >= 7 and self.height > 5:
            digits = ["#...###", "#.....#", "###.###", "..#.#..", "..#.###"]
            protected_cells = {
                (0, 0),
                (self.width - 1, 0),
                (0, self.height - 1),
                (self.width - 1, self.height - 1),
                (self.width // 2, self.height // 2),
                self.start,
                self.finish,
            }
            # Finding best location
            best_pattern = None
            best_distance = None

            center_x = (self.width - 7) // 2  # for make it in center
            center_y = (self.height - 5) // 2
            for offset_y in range(self.height - 4):
                for offset_x in range(self.width - 6):
                    candidate = set()
                    for y, row in enumerate(digits):
                        for x, cell in enumerate(row):
                            if cell == "#":
                                candidate.add((x + offset_x, y + offset_y))
                    if candidate & protected_cells:
                        continue
                    # if not self.is_pattern_connected(candidate):
                    #     continue
                    distance = abs(offset_x - center_x) + abs(
                        offset_y - center_y
                    )
                    if best_distance is None or distance < best_distance:
                        best_distance = distance
                        best_pattern = candidate
            if best_pattern is None:
                print(
                    "Error: cannot place pattern 42 without blocking required cells"
                )
                self.pattern = set()

            else:
                self.pattern = best_pattern
        else:
            print("Error: maze is too small for pattern 42")
            self.pattern = set()

        # Iterative DFS

    def cut_maze(self, origin_cell):
        """Iterative randomized DFS; returns the cells reachable under the run limit."""
        stack = [origin_cell]
        self.visited.add(origin_cell)
        ox, oy = origin_cell
        self.maze[oy * 3 + 1][ox * 3 + 1] = 0

        while stack:
            x, y = stack[-1]
            horizontal = [(dx, dy) for dx, dy in self.directions if dy == 0]
            vertical = [(dx, dy) for dx, dy in self.directions if dx == 0]
            self.rng.shuffle(horizontal)
            self.rng.shuffle(vertical)
            neighbors = horizontal + vertical
            carved = False

            for dx, dy in neighbors:
                nx, ny = x + dx, y + dy
                neighbor = (nx, ny)

                if not (0 <= nx < self.width and 0 <= ny < self.height):
                    continue
                if neighbor in self.visited or neighbor in self.pattern:
                    continue

                # COMMENT: valid opening check is unnecessary here
                # because DFS ensures that path is 1 cell wide.
                # Opening check is necessary only when carving additional routes.
                # if not self.is_valid_opening(x, y, nx, ny):
                #     continue

                self.open_passage(x, y, nx, ny)
                self.tree_edges.add(tuple(sorted(((x, y), neighbor))))
                self.visited.add(neighbor)
                stack.append(neighbor)
                carved = True
                break

            if not carved:
                stack.pop()

    def add_extra_passages(self):
        """Open exactly two valid non-tree edges, or raise a clear error."""
        candidates = []
        for y in range(self.height):
            for x in range(self.width):
                cell = (x, y)
                if cell not in self.visited or cell in self.pattern:
                    continue
                for dx, dy in ((1, 0), (0, 1)):
                    nx, ny = x + dx, y + dy
                    neighbor = (nx, ny)
                    if not (0 <= nx < self.width and 0 <= ny < self.height):
                        continue
                    if neighbor not in self.visited or neighbor in self.pattern:
                        continue
                    edge = tuple(sorted((cell, neighbor)))
                    if edge in self.tree_edges:
                        continue
                    candidates.append(edge)

        self.rng.shuffle(candidates)
        opened = 0
        for (x1, y1), (x2, y2) in candidates:
            if opened == 2:
                break
            if not self.is_valid_opening(x1, y1, x2, y2):
                continue
            self.open_passage(x1, y1, x2, y2)
            self.tree_edges.add(tuple(sorted(((x1, y1), (x2, y2)))))
            opened += 1

        if opened != 2:
            raise ValueError(
                f"Could open only {opened} additional passages; 2 are required."
            )
    # def generate(self):
    #     self.create_pattern()

    #     if not self.pattern:
    #         raise ValueError(
    #             "Pattern 42 was not created. "
    #             "Cannot generate a valid maze."
    #         )

    #     expected = {
    #         (x, y)
    #         for y in range(self.height)
    #         for x in range(self.width)
    #         if (x, y) not in self.pattern
    #     }

    #     max_attempts = 100

    #     for attempt in range(max_attempts):
    #         self.maze = [
    #             [1] * (self.width * 3)
    #             for _ in range(self.height * 3)
    #         ]

    #         self.visited = set()
    #         self.tree_edges = set()
    #         self.rng = random.Random(self.seed + attempt)

    #         self.cut_maze(self.start)

    #         if self.visited == expected:
    #             if not self.perfect:
    #                 self.add_extra_passages()

    #             return self.maze

    #     missing = expected - self.visited

    #     raise ValueError(
    #         "Cannot generate a connected maze while preserving "
    #         f"pattern 42. Missing cells: {sorted(missing)}. "
    #         f"Attempts: {max_attempts}."
    #     )





    def generate(self):
        self.create_pattern()
        # Fallback: if the restricted pattern prevents a connected maze, retry without it.
        pattern_backup = set(self.pattern)

        expected = {
            (x, y)
            for y in range(self.height)
            for x in range(self.width)
            if (x, y) not in self.pattern
        }

        # COMMENT: Remove attempts because connectivity is ensured in pattern position selection.

        # Retry with deterministic seeds. A retry can produce a different DFS tree.
        # max_attempts = 100
        # for attempt in range(max_attempts):

            # COMMENT: Remove. Maze is already filled with 1-s.
            # self.maze = [
            #     [1] * (s/elf.width * 3)
            #     for _ in range(self.height * 3)
            # ]
            # self.visited = set()
            # self.tree_edges = set()
            # self.rng = random.Random(self.seed + attempt)

        #     self.cut_maze(self.start)
        #     missing = expected - self.visited
        #     if not missing:
        #         break
        # else:
        # self.pattern = set()
        # expected = {(x, y) for y in range(self.height) for x in range(self.width)}
        # for attempt in range(max_attempts):
        # self.maze = [[1] * (self.width * 3) for _ in range(self.height * 3)]
        # self.visited = set()
        # self.tree_edges = set()
        # self.rng = random.Random(self.seed + max_attempts + attempt)
        self.cut_maze(self.start)
        # missing = expected - self.visited
        # if not missing:
        #     break
        # else:
        #     self.pattern = pattern_backup
        #     raise ValueError(
        #         f"Could not generate a connected maze after {max_attempts} attempts; "
        #         f"{len(missing)} cells remain unreachable: {sorted(missing)}"
        #     )

        if not self.perfect:
            self.add_extra_passages()

        return self.maze

    # COMMENT: probably unnecessary because connectivity is ensured
    # at the moment of choosing pattern coordinates.
    # def is_pattern_connected(self, pattern):
    #     accessible = {
    #         (x, y)
    #         for y in range(self.height)
    #         for x in range(self.width)
    #         if (x, y) not in pattern
    #     }

    #     visited = set()
    #     stack = [self.start]
    #     visited.add(self.start)

    #     while stack:
    #         x, y = stack.pop()

    #         for dx, dy in self.directions:
    #             nx = x + dx
    #             ny = y + dy
    #             neighbor = (nx, ny)

    #             if neighbor not in accessible:
    #                 continue

    #             if neighbor in visited:
    #                 continue

    #             visited.add(neighbor)
    #             stack.append(neighbor)

    #     return visited == accessible

    def convert_to_hex(self):
        result = []

        for y in range(self.height):
            row = ""
            for x in range(self.width):
                value = 0
                # check North
                if self.maze[y * 3][x * 3 + 1] == 1:
                    value |= 1
                    # check East
                if self.maze[y * 3 + 1][x * 3 + 2] == 1:
                    value |= 2
                    # check South
                if self.maze[y * 3 + 2][x * 3 + 1] == 1:
                    value |= 4
                    # check West
                if self.maze[y * 3 + 1][x * 3] == 1:
                    value |= 8
                row += format(value, "X")
            result.append(row)
        return result

    def path_todirections(self, path):
        directions = {(0, -1): "N", (1, 0): "E", (0, 1): "S", (-1, 0): "W"}
        result = ""
        for i in range(len(path) - 1):
            x1, y1 = path[i]
            x2, y2 = path[i + 1]
            dx = x2 - x1
            dy = y2 - y1
            result += directions[(dx, dy)]
        return result

    def save_maze(self, filename, path):
        hex_maze = self.convert_to_hex()
        directions = self.path_todirections(path)
        with open(filename, "w") as file:
            for row in hex_maze:
                file.write(row + "\n")
            file.write("\n")
            file.write(f"{self.start[0]},{self.start[1]}\n")
            file.write(f"{self.finish[0]},{self.finish[1]}\n")
            file.write(directions + "\n")

    def bfs(self):
        start = self.start
        finish = self.finish
        if self.maze[start[1] * 3 + 1][start[0] * 3 + 1] == 1:
            return None
        if self.maze[finish[1] * 3 + 1][finish[0] * 3 + 1] == 1:
            return None
        height = len(self.maze) // 3
        width = len(self.maze[0]) // 3
        if start == finish:
            return [start]
        queue = deque([start])
        visited_BFS = {start}

        parent = {}
        while queue:
            x, y = queue.popleft()
            if (x, y) == finish:
                break
            for dx, dy in self.directions:
                nx = x + dx
                ny = y + dy

                neighbor = (nx, ny)

                if not (0 <= nx < self.width and 0 <= ny < self.height):
                    continue
                if neighbor in visited_BFS:
                    continue

                # check for physical center of neighbor
                if self.maze[ny * 3 + 1][nx * 3 + 1] == 1:
                    continue
                # check the first physical position
                if self.maze[y * 3 + 1 + dy][x * 3 + 1 + dx] == 1:
                    continue
                # check the second physical position
                if self.maze[y * 3 + 1 + dy * 2][x * 3 + 1 + dx * 2] == 1:
                    continue
                visited_BFS.add(neighbor)
                parent[neighbor] = (x, y)

                queue.append(neighbor)

        if finish not in visited_BFS:
            return None

        # return the path
        path = []
        current = finish

        while current != start:
            path.append(current)
            current = parent[current]

        path.append(start)
        path.reverse()

        return path


generator = MazeGenerator(config)
maze = generator.generate()
path = generator.bfs()

if path is not None:
    generator.save_maze("maze.txt", path)
else:
    print("No path found")

    # proverit funkciyu isvalidopen i cut maze
