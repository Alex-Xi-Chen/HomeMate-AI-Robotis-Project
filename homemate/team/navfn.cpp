// Small C ABI for the installed Nav2 NavFn library. All coordinates include a
// lethal one-cell border. No robot or ROS handles cross this interface.
#include <nav2_navfn_planner/navfn.hpp>
#include <cmath>

extern "C" float reachable(int w, int h, unsigned char const *map,
                           int sx, int sy, int gx, int gy) noexcept {
    try {
        if (!map || w < 3 || h < 3 || w > 1024 || h > 1024) return -1;
        for (auto x : {sx, gx}) if (x <= 0 || x >= w - 1) return -1;
        for (auto y : {sy, gy}) if (y <= 0 || y >= h - 1) return -1;
        if (map[sy*w+sx] || map[gy*w+gx]) return -1;
        if (sx == gx && sy == gy) return 0;
        nav2_navfn_planner::NavFn planner(w, h);
        int start[] = {sx, sy}, goal[] = {gx, gy};
        planner.setCostmap(map, true, false);
        planner.setStart(start);
        planner.setGoal(goal);
        if (!planner.calcNavFnAstar([](){ return false; })) return -1;
        const float cost = planner.potarr[sy*w+sx];
        return std::isfinite(cost) && cost < POT_HIGH ? cost : -1;
    } catch (...) {
        return -1;
    }
}
