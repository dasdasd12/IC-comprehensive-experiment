`timescale 1ns/1ps

module rc2_lowpass #(
    parameter integer DATA_WIDTH = 16,
    parameter integer FRAC_BITS  = 16,
    parameter integer COEFF_BITS = 24,
    parameter integer ALPHA_Q    = 16769
)(
    input  wire                         clk,
    input  wire                         rst_n,
    input  wire signed [DATA_WIDTH-1:0] x_q10,
    output reg  signed [DATA_WIDTH-1:0] y_q10,
    output wire signed [DATA_WIDTH-1:0] stage1_q10_dbg,
    output wire signed [DATA_WIDTH-1:0] stage2_q10_dbg
);

    localparam integer INTERNAL_WIDTH = DATA_WIDTH + FRAC_BITS + 8;
    localparam signed [COEFF_BITS:0] ALPHA = ALPHA_Q;

    reg signed [INTERNAL_WIDTH-1:0] stage1;
    reg signed [INTERNAL_WIDTH-1:0] stage2;

    wire signed [INTERNAL_WIDTH-1:0] x_scaled =
        {{(INTERNAL_WIDTH-DATA_WIDTH){x_q10[DATA_WIDTH-1]}}, x_q10} <<< FRAC_BITS;

    function signed [INTERNAL_WIDTH-1:0] alpha_update;
        input signed [INTERNAL_WIDTH-1:0] diff;
        reg signed [INTERNAL_WIDTH+COEFF_BITS:0] product;
        reg signed [INTERNAL_WIDTH+COEFF_BITS:0] magnitude;
        begin
            product = diff * ALPHA;
            if (product >= 0) begin
                alpha_update = (product + (1 <<< (COEFF_BITS - 1))) >>> COEFF_BITS;
            end else begin
                magnitude = -product;
                alpha_update = -((magnitude + (1 <<< (COEFF_BITS - 1))) >>> COEFF_BITS);
            end
        end
    endfunction

    function signed [DATA_WIDTH-1:0] to_q10;
        input signed [INTERNAL_WIDTH-1:0] value;
        reg signed [INTERNAL_WIDTH-1:0] magnitude;
        begin
            if (value >= 0) begin
                to_q10 = (value + (1 <<< (FRAC_BITS - 1))) >>> FRAC_BITS;
            end else begin
                magnitude = -value;
                to_q10 = -((magnitude + (1 <<< (FRAC_BITS - 1))) >>> FRAC_BITS);
            end
        end
    endfunction

    wire signed [INTERNAL_WIDTH-1:0] stage1_next =
        stage1 + alpha_update(x_scaled - stage1);

    wire signed [INTERNAL_WIDTH-1:0] stage2_next =
        stage2 + alpha_update(stage1_next - stage2);

    assign stage1_q10_dbg = to_q10(stage1);
    assign stage2_q10_dbg = to_q10(stage2);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            stage1 <= {INTERNAL_WIDTH{1'b0}};
            stage2 <= {INTERNAL_WIDTH{1'b0}};
            y_q10 <= {DATA_WIDTH{1'b0}};
        end else begin
            stage1 <= stage1_next;
            stage2 <= stage2_next;
            y_q10 <= to_q10(stage2_next);
        end
    end

endmodule
