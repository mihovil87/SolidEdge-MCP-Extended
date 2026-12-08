"""Start the existing Solid Edge server with its original tools and parametric sketches."""
from solidedge_mcp.server import startup_server
from extension import mcp, register_tool
from extension import se_create_edge_chamfer, se_create_edge_round, se_identify_active_document
from native_sketch import se_create_persistent_sketch, se_native_sketch_profile
from parametric_sketch import se_create_parametric_rectangle, se_get_sketch_constraints, se_get_sketch_geometry
from profile_selection import se_select_existing_profile
from sketch_dimension import sketch_dimension
from sketch_position import se_sketch_position


def main():
    server = startup_server(mcp)
    register_tool(server, se_identify_active_document, read_only=True)
    register_tool(server, se_create_edge_round, destructive=True)
    register_tool(server, se_create_edge_chamfer, destructive=True)
    register_tool(server, se_create_parametric_rectangle)
    register_tool(server, se_get_sketch_geometry, read_only=True)
    register_tool(server, se_get_sketch_constraints, read_only=True)
    register_tool(server, sketch_dimension)
    register_tool(server, se_select_existing_profile)
    register_tool(server, se_create_persistent_sketch)
    register_tool(server, se_native_sketch_profile)
    register_tool(server, se_sketch_position)
    server.run()


if __name__ == "__main__":
    main()
