# -*- coding: utf-8 -*-
import base64
import json
from io import BytesIO

import qrcode

from odoo import api, fields, models


class DockStorage(models.Model):
    _name = "dock.storage"
    _description = "Dock Storage"

    name = fields.Char(string="Nombre de DOCK", required=True)
    ei = fields.One2many("sale.order.ei", "dock_id", string="Paquetes en DOCK")
    moves = fields.One2many("stock.move", "dock_id", string="Productos de Fulfillment en DOCK")
    state = fields.Selection([
        ('available', 'Disponible'),
        ('blocked', 'Bloqueado')
    ], string="Estado", default='available')

    qr_code_structure = fields.Char(
        string='QR Code',
        compute='_compute_qr_code',
        store=False
    )

    qr_image = fields.Image(
        string='QR Code Image',
        compute='_compute_qr_code',
        store=False
    )

    @api.depends('name')
    def _compute_qr_code(self):
        for record in self:
            record.qr_code_structure = json.dumps({"name": record.name})

            if not record.name:
                record.qr_image = False
                continue

            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=10,
                border=4,
            )
            qr.add_data(record.qr_code_structure)
            qr.make(fit=True)

            img = qr.make_image(fill_color="black", back_color="white")
            buffer = BytesIO()
            img.save(buffer, format='PNG')
            record.qr_image = base64.b64encode(buffer.getvalue())


class DockLog(models.Model):
    _name = "dock.log"
    _description = "Dock Log"

    bin_id = fields.Many2one("bin.storage", string="BIN")
    dock_id = fields.Many2one("dock.storage", string="DOCK")
    line_ids = fields.One2many("log.line", "dock_log_id")


class LogLineDock(models.Model):
    _inherit = "log.line"

    dock_log_id = fields.Many2one("dock.log", string="Dock Log")


class DockStockMove(models.Model):
    _inherit = "stock.move"

    on_dock = fields.Boolean(string="Está en DOCK", default=False, tracking=True)
    dock_id = fields.Many2one("dock.storage", string="DOCK Actual", tracking=True)

    @api.depends('on_dock')
    def _compute_wmds_state(self):
        return super()._compute_wmds_state()

    def _wmds_compute_logistics_state(self):
        state = super()._wmds_compute_logistics_state()
        if state == 'in_stock' and self.on_dock:
            return 'on_dock'
        return state

    def _wmds_get_staging_info(self):
        info = super()._wmds_get_staging_info()
        info.update({
            'on_dock': bool(self.on_dock),
            'dock_id': self.dock_id.id if self.dock_id else False,
            'dock_name': self.dock_id.name if self.dock_id else False,
        })
        return info

    def _wmds_clear_staging(self):
        super()._wmds_clear_staging()
        self.write({'on_dock': False, 'dock_id': False})

    def _wmds_apply_dispatch_qty(self, qty):
        super()._wmds_apply_dispatch_qty(qty)
        for move in self:
            if move.dispatched and (move.on_dock or move.dock_id):
                move.write({'on_dock': False})


class SaleOrderEIDock(models.Model):
    _inherit = "sale.order.ei"

    on_dock = fields.Boolean(string="Está en DOCK", default=False, tracking=True)
    dock_id = fields.Many2one("dock.storage", string="DOCK Actual", tracking=True)

    def _wmds_get_staging_info(self):
        info = super()._wmds_get_staging_info()
        info.update({
            'on_dock': bool(self.on_dock),
            'dock_id': self.dock_id.id if self.dock_id else False,
            'dock_name': self.dock_id.name if self.dock_id else False,
        })
        return info

    def _wmds_clear_staging(self, reason=False):
        super()._wmds_clear_staging(reason=reason)
        to_clear = self.filtered(lambda t: t.on_dock or t.dock_id)
        if to_clear:
            to_clear.write({'on_dock': False, 'dock_id': False})


class SaleOrderDock(models.Model):
    _inherit = "sale.order"

    def _wmds_release_staging_on_cancel(self):
        super()._wmds_release_staging_on_cancel()
        for record in self:
            ei_tags = self.env['sale.order.ei'].sudo().search([
                ('so_id', '=', record.id),
                ('on_dock', '=', True),
            ])
            for tag in ei_tags:
                loc_info = f"DOCK {tag.dock_id.name}" if tag.dock_id else "DOCK"
                tag.write({'on_dock': False, 'dock_id': False})
                self.env['wmds.log'].sudo().create({
                    'sale': record.id,
                    'log': f"Paquete {tag.display_name_custom} removido automáticamente de {loc_info} por cancelación.",
                    'user': self.env.user.id,
                })
