"""Start the existing Solid Edge server with its original tools and parametric sketches."""
from solidedge_mcp.server import startup_server
from extension import mcp, register_tool
from extension import se_create_edge_chamfer, se_create_edge_round, se_identify_active_document
from geometry_tool import register_geometry_selection
from native_sketch import se_create_persistent_sketch, se_native_sketch_profile
from dimension_link import se_link_dimension
from multi_cutout import se_create_multi_profile_cutout
from cutout_arrangement import se_create_cutout_arrangement
from parametric_circle import se_create_parametric_circle
from parametric_polygon import se_create_parametric_polygon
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
    register_tool(server, se_create_parametric_polygon)
    register_tool(server, se_create_parametric_circle)
    register_tool(server, se_create_cutout_arrangement, destructive=True)
    register_tool(server, se_create_multi_profile_cutout, destructive=True)
    register_tool(server, se_link_dimension)
    register_tool(server, se_get_sketch_geometry, read_only=True)
    register_tool(server, se_get_sketch_constraints, read_only=True)
    register_tool(server, sketch_dimension)
    register_tool(server, se_select_existing_profile)
    register_tool(server, se_create_persistent_sketch)
    register_tool(server, se_native_sketch_profile)
    register_tool(server, se_sketch_position)
    register_geometry_selection(server)
    server.run()


if __name__ == "__main__":
    main()
