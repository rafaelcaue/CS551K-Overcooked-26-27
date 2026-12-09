// Starter code

+turn(Match, Tick) : true
    <- .random([north, south, east, west], Direction);
       act(Match, Tick, Direction).
